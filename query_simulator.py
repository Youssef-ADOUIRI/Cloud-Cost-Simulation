# ============================================================
# query_simulator.py — Query Cost Simulator with Detailed Output
# ============================================================

import json
from config import Constants, DefaultStats
from schema import Schema
from db_configs import TYPE_SIZES
import math
import json


class QuerySimulator:
    """
    Simulates the cost of MongoDB-style queries on a distributed
    document database, printing all intermediate calculation steps.
    """

    def __init__(self, settings, db_collections):
        """
        Parameters
        ----------
        settings       : dict — the full input JSON (collections, stats, queries)
        db_collections : dict — collection defs from get_db_config()
        """
        self.settings = settings
        self.db_collections = db_collections
        self.nb_servers = settings.get("nb_servers", DefaultStats.NB_SERVERS)

        # Build quick lookup: collection_name → its settings block
        self._coll_settings = {}
        for key, val in settings.items():
            if isinstance(val, dict) and "nb_values" in val:
                self._coll_settings[key] = val
    # ─────────────────────────────────────────────────────────
    # Selectivity estimation
    # ─────────────────────────────────────────────────────────
    def estimate_selectivity(self, collection_name, filters):
        """
        Estimate how many documents match the given filters.
        Uses statistics from settings when available.
        """
        coll = self._coll_settings.get(collection_name, {})
        stats = coll.get("statistics", {})
        nb_total = coll.get("nb_values", 0)

        if nb_total == 0:
            return 1

        # 1. Check for unique ID filter -> 1 document
        unique_ids = {
            "Product": "IDP", "Client": "IDC", "Warehouse": "IDW",
        }
        uid = unique_ids.get(collection_name)
        if uid and uid in filters:
            return 1

        # 2. Check explicit statistics (e.g. "brand_apple": "50/100000")
        for key, value in filters.items():
            stat_key = f"{key}_{value}".lower()
            if stat_key in stats:
                try:
                    num, den = map(float, stats[stat_key].split('/'))
                    return int(nb_total * (num / den))
                except Exception:
                    pass

        # 3. Known heuristic distributions (BEFORE generic sharding fallback)
        if collection_name == "OrderLine":
            if "IDC" in filters:
                # A client makes ~100 orders with ~20 products each
                return DefaultStats.ORDERS_PER_CLIENT * DefaultStats.PRODUCTS_PER_CLIENT
            if "IDP" in filters:
                return int(nb_total / DefaultStats.NB_PRODUCTS)
            if "date" in filters:
                return int(nb_total / DefaultStats.NB_DATES)

        if collection_name == "Stock":
            if "IDP" in filters and "IDW" in filters:
                return 1  # unique (product, warehouse) pair
            if "IDP" in filters:
                return DefaultStats.NB_WAREHOUSES  # stock in all warehouses
            if "IDW" in filters:
                return DefaultStats.NB_PRODUCTS     # all products in a warehouse

        # 4. Sharding key filter on non-unique -> hits 1 shard worth of docs
        sharding_raw = coll.get("Sharding", "")
        sharding_keys = sharding_raw if isinstance(sharding_raw, list) else [sharding_raw]
        if sharding_keys and all(k in filters for k in sharding_keys):
            return int(nb_total / self.nb_servers)

        # 5. Default: assume filter returns all docs on one server
        return int(nb_total / self.nb_servers)

    # ─────────────────────────────────────────────────────────
    # Core cost calculation
    # ─────────────────────────────────────────────────────────
    def calculate_cost(self, query_id, query_obj):
        """
        Calculate and print the detailed cost breakdown for a query.

        Returns a dict with the final metrics.
        """
        coll_name   = query_obj["collection"]
        filters     = query_obj.get("filters", {})
        projections = query_obj.get("projections", {})
        group       = query_obj.get("group", None)
        join        = query_obj.get("join", None)
        frequency   = query_obj.get("frequency", 1)

        coll_settings = self._coll_settings.get(coll_name, {})
        if not coll_settings:
            print(f"  ⚠ Collection '{coll_name}' not found in settings!")
            return {"error": f"Collection '{coll_name}' not defined"}

        # Check if collection exists in active DB config; if embedded, resolve to parent
        resolved_name = coll_name
        if coll_name not in self.db_collections:
            # Collection is embedded — find parent
            parent_name, parent_info = Schema._resolve_collection(coll_name, self.db_collections)
            if parent_name:
                print(f"  ⚠ Collection '{coll_name}' is embedded in this DB config.")
                print(f"    → Redirecting to parent collection '{parent_name}'")
                resolved_name = parent_name
                # Use parent's settings for sharding, indexes, nb_values
                coll_settings = self._coll_settings.get(parent_name, coll_settings)
            else:
                print(f"  ⚠ Collection '{coll_name}' not found in DB config!")

        nb_values = coll_settings.get("nb_values", 0)
        sharding_raw = coll_settings.get("Sharding", "N/A")
        sharding_keys = sharding_raw if isinstance(sharding_raw, list) else [sharding_raw]
        sharding_key = ', '.join(sharding_keys)
        indexes = coll_settings.get("index", [])

        # ── Sharding analysis ──
        is_sharding_match = all(k in filters for k in sharding_keys)
        nb_hit_servers = 1 if is_sharding_match else self.nb_servers

        # ── Output estimation ──
        nb_outputs = self.estimate_selectivity(coll_name, filters)
        

        # ── Sizes (base — before group adjustments) ──
        projections_size = Schema.get_projection_size(coll_name, projections, self.db_collections)
        filters_size = Schema.get_projection_size(coll_name, filters, self.db_collections)

        # ── Handle aggregation (GROUP BY) ──
        group_key_field = ""
        aggregations = {}
        if group:
            group_key_field = group.get("group_key", "")
            aggregations = group.get("aggregations", {})

            # --- Estimate distinct values for the group key ---
            distinct_map = {
                "IDP": DefaultStats.NB_PRODUCTS,
                "IDC": DefaultStats.NB_CLIENTS,
                "IDW": DefaultStats.NB_WAREHOUSES,
                "date": DefaultStats.NB_DATES,
            }
            if group_key_field in distinct_map:
                nb_outputs = min(nb_outputs, distinct_map[group_key_field])
            elif group_key_field:
                nb_outputs = max(1, nb_outputs // 10)

            print(f"  ── Aggregation ────────────────────────────────────")
            print(f"  Group key:                {group_key_field}")
            print(f"  Aggregations:             {aggregations}")
            print(f"  Estimated distinct groups: {nb_outputs:,}")

        # ── Compute query_size and output_size ──
        # group_size = size of the group clause in the query message
        if group:
            # group key field + each aggregation source field
            agg_fields = list(aggregations.values())  # source fields
            # group_clause_fields = [group_key_field] + agg_fields
            group_size = len(agg_fields) * (50 + Constants.KEY_OVERHEAD)
        else:
            group_size = 0
        print(f"projections_size: {projections_size}")
        print(f"filters_size: {filters_size}")
        print(f"group_size: {group_size}")
        query_size = projections_size + filters_size + group_size

        if group:
            # After GROUP BY the output doc contains:
            #   - the group key field
            #   - each aggregation result (alias → integer/number)
            group_key_size = Schema.get_projection_size(coll_name, {group_key_field: 1}, self.db_collections)
            agg_output_size = len(aggregations) * (TYPE_SIZES.get("integer", 8) + Constants.KEY_OVERHEAD)
            output_size = group_key_size + agg_output_size
            print(f"  Group output size:        {output_size} B  "
                  f"(key={group_key_size} + {len(aggregations)} agg × {TYPE_SIZES.get('integer', 8) + Constants.KEY_OVERHEAD})")
        else:
            output_size = projections_size
        doc_size = Schema.get_doc_size(coll_name, self.db_collections)
        nb_indexes = len(indexes)

        # ── Index check ──
        has_local_index = any(f in indexes for f in filters)
        local_index_field = next((f for f in filters if f in indexes), "None")

        # ── Pointers per working server ──
        docs_per_server = nb_values / self.nb_servers
        if has_local_index:
            # Index scan: matching docs distributed across hit servers
            nb_pointers = max(1, nb_outputs / nb_hit_servers)
        else:
            nb_pointers = docs_per_server  # full scan on each working server

        # ══════════════════════════════════════════════════════
        # NETWORK VOLUME
        # ══════════════════════════════════════════════════════
        net_vol = nb_hit_servers * query_size + nb_outputs * output_size

        # ══════════════════════════════════════════════════════
        # RAM VOLUME
        # ══════════════════════════════════════════════════════
        ram_vol = nb_indexes * Constants.INDEX_SIZE + nb_pointers * doc_size

        # ── Print Network Metrics ──
        print(f"\n  ── Network Metrics ─────────────────────────────────")
        print(f"  Sharding key:             {sharding_key}")
        print(f"  Filter on sharding key:   {'Yes' if is_sharding_match else 'No'}")
        print(f"  Sharding (hit servers):   {nb_hit_servers:,}")
        print(f"  Query size:               {query_size:,} B")
        print(f"  Nb outputs:               {nb_outputs:,}")
        print(f"  Output size:              {output_size:,} B")
        print(f"  Network Vol (B) = {nb_hit_servers:,} × {query_size:,}"
              f" + {nb_outputs:,} × {output_size:,}")
        print(f"                  = {nb_hit_servers * query_size:,.0f}"
              f" + {nb_outputs * output_size:,.0f}")
        print(f"                  = {net_vol:,.0f} B  ({net_vol:.2e} B)")

        # ── Print RAM Metrics ──
        print(f"\n  ── RAM / Server Metrics ────────────────────────────")
        print(f"  Nb indexes:               {nb_indexes}")
        print(f"  Index fields:             {indexes}")
        print(f"  Local index used:         {'Yes (' + local_index_field + ')' if has_local_index else 'No → Full scan'}")
        print(f"  Docs per server:          {docs_per_server:,.0f}")
        print(f"  Nb pointers / server:     {nb_pointers:,}")
        print(f"  Collection doc size:      {doc_size:,} B")
        print(f"  RAM Vol = {nb_indexes} × {Constants.INDEX_SIZE:,.0f}"
              f" + {nb_pointers:,} × {doc_size:,}")
        print(f"          = {nb_indexes * Constants.INDEX_SIZE:,.0f}"
              f" + {nb_pointers * doc_size:,.0f}")
        print(f"          = {ram_vol:,.0f} B  ({ram_vol:.2e} B)")

        # ══════════════════════════════════════════════════════
        # JOIN HANDLING
        # ══════════════════════════════════════════════════════
        if join:
            j_result = self._calculate_join(join, nb_outputs)
            net_vol += j_result["net_vol"]
            ram_vol += j_result["ram_vol"]
            print(f"\n  ── After Join ──────────────────────────────────────")
            print(f"  Total Network Vol:        {net_vol:,.0f} B  ({net_vol:.2e} B)")
            print(f"  Total RAM Vol:            {ram_vol:,.0f} B  ({ram_vol:.2e} B)")

        # ══════════════════════════════════════════════════════
        # COST & IMPACT
        # ══════════════════════════════════════════════════════
        time_s   = net_vol / Constants.BANDWIDTH + ram_vol / Constants.RAM_SPEED
        co2_kg   = net_vol * Constants.NET_CO2_KG + ram_vol * Constants.RAM_CO2_KG
        budget_e = net_vol * Constants.NET_PRICE_EURO

        print(f"\n  ── Cost & Impact ───────────────────────────────────")
        print(f"  Time = {net_vol:.2e} / {Constants.BANDWIDTH:.2e}"
              f" + {ram_vol:.2e} / {Constants.RAM_SPEED:.2e}")
        print(f"       = {net_vol / Constants.BANDWIDTH:.2e}"
              f" + {ram_vol / Constants.RAM_SPEED:.2e}")
        print(f"       = {time_s:.2e} s")
        print(f"")
        print(f"  kgCO₂ = {net_vol:.2e} × {Constants.NET_CO2_KG:.1e}"
              f" + {ram_vol:.2e} × {Constants.RAM_CO2_KG:.1e}")
        print(f"        = {net_vol * Constants.NET_CO2_KG:.2e}"
              f" + {ram_vol * Constants.RAM_CO2_KG:.2e}")
        print(f"        = {co2_kg:.2e} kgCO₂eq")
        print(f"")
        print(f"  Budget = {net_vol:.2e} × 0.011 / 10^9")
        print(f"         = {budget_e:.2e} €")

        # ── Per-frequency cost ──
        if frequency > 1:
            print(f"\n  ── With frequency = {frequency:,} ──")
            print(f"  Total Time   = {time_s:.2e} × {frequency:,} = {time_s * frequency:.2e} s")
            print(f"  Total kgCO₂  = {co2_kg:.2e} × {frequency:,} = {co2_kg * frequency:.2e} kgCO₂eq")
            print(f"  Total Budget = {budget_e:.2e} × {frequency:,} = {budget_e * frequency:.2e} €")

        return {
            "query_id": query_id,
            "collection": coll_name,
            "strategy": "Unicast" if nb_hit_servers == 1 else "Broadcast",
            "algorithm": ("Index Scan (" + local_index_field + ")") if has_local_index else "Full Scan",
            "nb_hit_servers": nb_hit_servers,
            "nb_outputs": nb_outputs,
            "network_vol_B": net_vol,
            "ram_vol_B": ram_vol,
            "time_s": time_s,
            "co2_kg": co2_kg,
            "budget_euro": budget_e,
            "frequency": frequency,
            "total_time_s": time_s * frequency,
            "total_co2_kg": co2_kg * frequency,
            "total_budget_euro": budget_e * frequency,
            # Extra metadata for dashboard
            "_sharding_key": sharding_key,
            "_docs_per_server": docs_per_server,
            "_nb_pointers": nb_pointers,
            "_doc_size": doc_size,
            "_query_size": query_size,
            "_output_size": output_size,
            "_nb_indexes": nb_indexes,
            "_indexes": indexes,
            "_has_local_index": has_local_index,
            "_local_index_field": local_index_field,
        }

    # ─────────────────────────────────────────────────────────
    # Join sub-query
    # ─────────────────────────────────────────────────────────
    def _calculate_join(self, join_obj, nb_outer_docs):
        """
        Calculate the cost of a join (sub-query for each outer doc).
        """
        j_coll  = join_obj["collection"]
        j_filt  = join_obj.get("filters", {})
        j_proj  = join_obj.get("projections", {})

        j_settings = self._coll_settings.get(j_coll, {})
        j_sharding_raw = j_settings.get("Sharding", "")
        j_sharding_keys = j_sharding_raw if isinstance(j_sharding_raw, list) else [j_sharding_raw]
        j_sharding_key = ', '.join(j_sharding_keys)
        j_indexes = j_settings.get("index", [])
        j_nb_values = j_settings.get("nb_values", 0)

        # Sharding on join collection
        is_join_sharding_match = all(k in j_filt for k in j_sharding_keys)
        j_hit_servers = 1 if is_join_sharding_match else self.nb_servers

        # Sizes
        j_query_msg = {"filters": j_filt, "projections": j_proj}
        j_filters_size = Schema.get_projection_size(j_coll, j_filt, self.db_collections)
        j_projections_size = Schema.get_projection_size(j_coll, j_proj, self.db_collections)
        j_query_size = j_filters_size + j_projections_size
        j_output_size = Schema.get_projection_size(j_coll, j_proj, self.db_collections)
        j_doc_size = Schema.get_doc_size(j_coll, self.db_collections)

        # Each outer doc triggers a sub-query → 1 result expected from join
        j_nb_outputs_per_lookup = 1

        # Index on join collection?
        j_has_index = any(f in j_indexes for f in j_filt)
        j_index_field = next((f for f in j_filt if f in j_indexes), "None")
        j_nb_indexes = len(j_indexes)

        # Network for join: for EACH outer doc
        # = nb_outer × (hit_servers × query_size + 1 × output_size)
        j_net_vol = nb_outer_docs * (j_hit_servers * j_query_size + j_nb_outputs_per_lookup * j_output_size)

        # RAM for join: for EACH outer doc
        if j_has_index:
            j_pointers = j_nb_outputs_per_lookup
        else:
            j_pointers = int(j_nb_values / self.nb_servers)

        j_ram_vol = nb_outer_docs * (j_nb_indexes * Constants.INDEX_SIZE + j_pointers * j_doc_size)

        print(f"\n  ── Join → {j_coll} ──────────────────────────────────")
        print(f"  Join collection:          {j_coll}")
        print(f"  Sharding key:             {j_sharding_key}")
        print(f"  Filter on sharding key:   {'Yes' if is_join_sharding_match else 'No'}")
        print(f"  Hit servers per lookup:   {j_hit_servers:,}")
        print(f"  Index used:               {'Yes (' + j_index_field + ')' if j_has_index else 'No'}")
        print(f"  Nb outer docs (lookups):  {nb_outer_docs:,}")
        print(f"  Output size per lookup:   {j_output_size:,} B")
        print(f"  Join doc size:            {j_doc_size:,} B")
        print(f"")
        print(f"  Join Network Vol = {nb_outer_docs:,} × ({j_hit_servers:,} × {j_query_size}"
              f" + {j_nb_outputs_per_lookup} × {j_output_size})")
        print(f"                   = {nb_outer_docs:,} × {j_hit_servers * j_query_size + j_nb_outputs_per_lookup * j_output_size:,}")
        print(f"                   = {j_net_vol:,.0f} B  ({j_net_vol:.2e} B)")
        print(f"")
        print(f"  Join RAM Vol     = {nb_outer_docs:,} × ({j_nb_indexes} × {Constants.INDEX_SIZE:,.0f}"
              f" + {j_pointers:,} × {j_doc_size:,})")
        print(f"                   = {nb_outer_docs:,} × {j_nb_indexes * Constants.INDEX_SIZE + j_pointers * j_doc_size:,.0f}")
        print(f"                   = {j_ram_vol:,.0f} B  ({j_ram_vol:.2e} B)")

        return {"net_vol": j_net_vol, "ram_vol": j_ram_vol}