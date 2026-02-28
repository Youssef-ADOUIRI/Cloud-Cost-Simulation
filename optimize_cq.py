"""
optimize_cq.py - Find the best DB config, sharding and indexes for CQ1-CQ3.

Iterates over:
  - 5 DB configs (DB1-DB5)
  - Candidate sharding keys per collection
  - Candidate index sets per collection
and reports the configuration that minimizes TOTAL cost (time, budget, CO2).
"""

import sys, io, itertools, json
from contextlib import redirect_stdout
from db_configs import get_db_config, DB_LABELS
from query_simulator import QuerySimulator

# ── Statistics ────────────────────────────────────────────────
STATS = {
    "nb_clients":           10_000_000,
    "nb_products":          100_000,
    "nb_order_lines":       4_000_000_000,
    "nb_warehouses":        200,
    "nb_stock_per_product": 200,
    "avg_categories":       2,
    "nb_brands":            5_000,
    "nb_dates":             365,
    "nb_ol_per_product":    40_000,
}

# ── The 3 exam queries ───────────────────────────────────────
# CQ1: SELECT description FROM Product WHERE categorie = 'Smartphone'
CQ1 = {
    "collection": "Product",
    "filters": {"categorie": "smartphone"},
    "projections": {"description": 1},
    "frequency": 1000,
}

# CQ2: SELECT OL.Quantity, P.price
#      FROM OrderLine OL JOIN Product P ON OL.IDP = P.IDP
#      WHERE IDC=125 AND Brand='Thomson'
CQ2 = {
    "collection": "OrderLine",
    "filters": {"IDC": 125},
    "projections": {"quantity": 1},
    "frequency": 1000,
    "join": {
        "collection": "Product",
        "filters": {"IDP": "$IDP", "brand": "Thomson"},
        "projections": {"price": 1},
    },
}

# CQ3: SELECT P.name, NB
#      FROM Product P JOIN (
#          SELECT S.IDP, SUM(Quantity) AS NB FROM Stock GROUP BY S.IDP
#      ) SI ON P.IDP=SI.IDP
CQ3 = {
    "collection": "Stock",
    "filters": {},
    "projections": {"IDP": 1, "quantity": 1},
    "frequency": 1,
    "group": {"group_key": "IDP", "aggregations": {"NB": "quantity"}},
    "join": {
        "collection": "Product",
        "filters": {"IDP": "$IDP"},
        "projections": {"name": 1},
    },
}

QUERIES = {"CQ1": CQ1, "CQ2": CQ2, "CQ3": CQ3}

# ── Candidate sharding keys and indexes per collection ──────
# Only fields that make sense as sharding keys / indexes
SHARDING_OPTIONS = {
    "Product":   ["IDP", "brand"],
    "OrderLine": ["IDC", "IDP"],
    "Stock":     ["IDP", "IDW"],
    "Warehouse": ["IDW"],
    "Client":    ["IDC"],
}

# Candidate index sets (subsets of useful fields)
INDEX_OPTIONS = {
    "Product":   [["IDP"], ["IDP", "brand"], ["brand"]],
    "OrderLine": [["IDC"], ["IDP"], ["IDC", "IDP"]],
    "Stock":     [["IDP"], ["IDW"], ["IDP", "IDW"]],
    "Warehouse": [["IDW"]],
    "Client":    [["IDC"]],
}


def collections_used(db_name):
    """Return the set of top-level collections present in a given DB config."""
    db = get_db_config(db_name, STATS)
    return set(db.keys())


def try_config(db_name, coll_overrides):
    """
    Run all 3 queries under a given DB + collection settings.
    Returns (total_time, total_budget, total_co2, per_query_results) or None on error.
    """
    db = get_db_config(db_name, STATS)

    settings = {"nb_servers": 1000}
    for coll_name, cfg in coll_overrides.items():
        settings[coll_name] = cfg

    # Add statistics for selectivity
    settings["Product"] = settings.get("Product", {})
    settings["Product"].setdefault("statistics", {})
    settings["Product"]["statistics"]["categorie_smartphone"] = "1000/100000"
    settings["Product"]["statistics"]["brand_thomson"] = "100/100000"

    # Silence the verbose prints from calculate_cost
    sim = QuerySimulator(settings, db)
    per_q = {}
    total_time = 0
    total_budget = 0
    total_co2 = 0

    for qid, qobj in QUERIES.items():
        # Check if the query's collection exists in this DB config
        coll = qobj["collection"]
        if coll not in db and coll not in settings:
            # Collection is embedded — simulator handles redirection
            pass

        buf = io.StringIO()
        with redirect_stdout(buf):
            r = sim.calculate_cost(qid, qobj)

        if "error" in r:
            return None

        per_q[qid] = r
        total_time += r.get("total_time_s", 0)
        total_budget += r.get("total_budget_euro", 0)
        total_co2 += r.get("total_co2_kg", 0)

    return total_time, total_budget, total_co2, per_q


def generate_configs(db_name):
    """Generate all (sharding, index) combinations for collections used in CQ queries."""
    top_colls = collections_used(db_name)

    # Collections that our queries touch
    needed = {"Product", "OrderLine", "Stock"}
    present = needed & top_colls

    # For embedded collections we don't set sharding/index
    # Only iterate over collections that are top-level in this DB config

    # Default nb_values for each collection
    nb_vals = {
        "Product": 100_000,
        "OrderLine": 4_000_000_000,
        "Stock": 20_000_000,
        "Warehouse": 200,
        "Client": 10_000_000,
    }

    # Build iterables for each present collection
    coll_variants = {}
    for coll in present:
        shardings = SHARDING_OPTIONS.get(coll, [""])
        indexes = INDEX_OPTIONS.get(coll, [[]])
        variants = []
        for sh in shardings:
            for idx in indexes:
                variants.append({
                    "nb_values": nb_vals[coll],
                    "Sharding": sh,
                    "index": idx,
                    "statistics": {},
                })
        coll_variants[coll] = variants

    # Collections that are needed but not present (embedded) — add dummy entries
    for coll in (needed - present):
        # Embedded: still needs an entry in settings for nb_values
        coll_variants[coll] = [{
            "nb_values": nb_vals[coll],
            "Sharding": "",
            "index": [],
            "statistics": {},
        }]

    # Also add non-query collections with defaults
    for coll in (top_colls - needed):
        coll_variants[coll] = [{
            "nb_values": nb_vals.get(coll, 1000),
            "Sharding": SHARDING_OPTIONS.get(coll, [""])[0],
            "index": INDEX_OPTIONS.get(coll, [[]])[0],
            "statistics": {},
        }]

    # Cartesian product of all collection variants
    coll_names = sorted(coll_variants.keys())
    for combo in itertools.product(*(coll_variants[c] for c in coll_names)):
        yield {coll_names[i]: combo[i] for i in range(len(coll_names))}


# ══════════════════════════════════════════════════════════════
# Main: brute-force search
# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    best_overall = None
    best_cost = float("inf")
    all_results = []

    print("=" * 80)
    print("  OPTIMIZING DB CONFIG, SHARDING & INDEXES FOR CQ1-CQ3")
    print("=" * 80)

    for db_name in ["DB1", "DB2", "DB3", "DB4", "DB5"]:
        db_label = DB_LABELS[db_name]
        n_configs = 0
        db_best_cost = float("inf")
        db_best = None

        for coll_cfg in generate_configs(db_name):
            n_configs += 1
            result = try_config(db_name, coll_cfg)
            if result is None:
                continue

            total_time, total_budget, total_co2, per_q = result
            # Use total_time as the primary optimization metric
            cost = total_time

            entry = {
                "db": db_name,
                "config": {c: {"Sharding": v["Sharding"], "index": v["index"]}
                           for c, v in coll_cfg.items()
                           if c in {"Product", "OrderLine", "Stock"}},
                "total_time": total_time,
                "total_budget": total_budget,
                "total_co2": total_co2,
                "per_query": per_q,
            }
            all_results.append(entry)

            if cost < db_best_cost:
                db_best_cost = cost
                db_best = entry

            if cost < best_cost:
                best_cost = cost
                best_overall = entry

        if db_best:
            print(f"\n  {db_name} ({db_label})")
            print(f"    Tested {n_configs} configurations")
            print(f"    Best total_time = {db_best['total_time']:.4f} s")
            for c, v in db_best["config"].items():
                print(f"      {c}: Sharding={v['Sharding']}, Index={v['index']}")
            for qid, r in db_best["per_query"].items():
                print(f"      {qid}: {r['strategy']:<10} {r['algorithm']:<20} "
                      f"time={r['total_time_s']:.4f}s  servers={r['nb_hit_servers']}")
        else:
            print(f"\n  {db_name} ({db_label}): all configurations failed")

    # ── Grand winner ──────────────────────────────────────────
    print("\n" + "=" * 80)
    print("  OPTIMAL CONFIGURATION")
    print("=" * 80)
    if best_overall:
        b = best_overall
        print(f"  DB Config:   {b['db']}  ({DB_LABELS[b['db']]})")
        print(f"  Total Time:  {b['total_time']:.4f} s")
        print(f"  Total CO2:   {b['total_co2']:.6f} kgCO2eq")
        print(f"  Total Budget:{b['total_budget']:.8f} E")
        print()
        for c, v in b["config"].items():
            print(f"  {c:15s} -> Sharding: {v['Sharding']:5s}  Index: {v['index']}")
        print()
        print(f"  {'Query':<6} {'Strategy':<12} {'Algorithm':<22} {'Servers':>8} "
              f"{'nb_out':>10} {'Time(s)':>12} {'Budget(E)':>12}")
        print("  " + "-" * 86)
        for qid, r in b["per_query"].items():
            print(f"  {qid:<6} {r['strategy']:<12} {r['algorithm']:<22} "
                  f"{r['nb_hit_servers']:>8} {r['nb_outputs']:>10,} "
                  f"{r['total_time_s']:>12.4f} {r['total_budget_euro']:>12.8f}")

    # ── Top 5 overall ─────────────────────────────────────────
    all_results.sort(key=lambda x: x["total_time"])
    print("\n" + "=" * 80)
    print("  TOP 5 CONFIGURATIONS (by total time)")
    print("=" * 80)
    for rank, entry in enumerate(all_results[:5], 1):
        e = entry
        cfg_str = "  ".join(
            f"{c}(S={v['Sharding']},I={v['index']})"
            for c, v in e["config"].items()
        )
        print(f"  #{rank}: {e['db']}  time={e['total_time']:.4f}s  "
              f"co2={e['total_co2']:.6f}kg  budget={e['total_budget']:.8f}E")
        print(f"       {cfg_str}")

    print()
