# ============================================================
# main.py — Big Data Cost Simulator Entry Point
# ============================================================

import json
import sys
import os

# Fix Windows console encoding for Unicode characters
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from config import Constants, DefaultStats
from db_configs import get_db_config, DB_LABELS
from schema import Schema
from query_simulator import QuerySimulator


def load_settings(filepath="settings.json"):
    """Load simulation settings from a JSON file."""
    abs_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filepath)
    with open(abs_path, "r", encoding="utf-8") as f:
        return json.load(f)


def print_header(settings, db_name, db_collections):
    """Print the simulation header with all parameters."""
    stats = settings.get("statistics", {})

    print("=" * 65)
    print("    BIG DATA COST SIMULATOR")
    print("=" * 65)

    # ── Database Configuration ──
    print(f"\n  📦 Database Configuration: {db_name}")
    print(f"     {DB_LABELS.get(db_name, 'Unknown')}")

    # ── General Parameters ──
    print(f"\n  ── Simulation Parameters ──────────────────────────────")
    print(f"  Nb servers:               {settings.get('nb_servers', DefaultStats.NB_SERVERS):,}")
    print(f"  Nb clients:               {stats.get('nb_clients', DefaultStats.NB_CLIENTS):,}")
    print(f"  Nb products:              {stats.get('nb_products', DefaultStats.NB_PRODUCTS):,}")
    print(f"  Nb order lines:           {stats.get('nb_order_lines', DefaultStats.NB_ORDER_LINES):,}")
    print(f"  Nb warehouses:            {stats.get('nb_warehouses', DefaultStats.NB_WAREHOUSES):,}")
    print(f"  Nb stock entries:         {stats.get('nb_stock_per_product', 200) * stats.get('nb_products', DefaultStats.NB_PRODUCTS):,}")
    print(f"  Avg categories/product:   {stats.get('avg_categories', DefaultStats.AVG_CATEGORIES)}")
    print(f"  Nb brands:                {stats.get('nb_brands', DefaultStats.NB_BRANDS):,}")
    print(f"  Nb dates:                 {stats.get('nb_dates', DefaultStats.NB_DATES)}")

    # ── Infrastructure Parameters ──
    print(f"\n  ── Infrastructure Parameters ──────────────────────────")
    print(f"  Network bandwidth:        {Constants.BANDWIDTH:.2e} B/s")
    print(f"  Network price:            {Constants.NET_PRICE_EURO:.1e} €/B")
    print(f"  Network CO₂:              {Constants.NET_CO2_KG:.1e} kgCO₂eq/B")
    print(f"  RAM bandwidth:            {Constants.RAM_SPEED:.2e} B/s")
    print(f"  RAM CO₂:                  {Constants.RAM_CO2_KG:.1e} kgCO₂eq/B")
    print(f"  Index size:               {Constants.INDEX_SIZE:,} B")
    print(f"  Query message size:       {Constants.QUERY_MSG_SIZE} B")

    # ── Document & Collection Sizes ──
    Schema.print_doc_sizes(db_collections)


def print_summary(results):
    """Print a final summary table of all queries."""
    print("\n" + "=" * 65)
    print("    SIMULATION SUMMARY")
    print("=" * 65)

    # Header
    print(f"\n  {'Query':<8} {'Collection':<12} {'Strategy':<12} {'Algorithm':<20} "
          f"{'Net Vol':>12} {'RAM Vol':>12} {'Time (s)':>12} {'CO₂ (kg)':>12} {'Budget (€)':>12}")
    print("  " + "─" * 112)

    total_time = 0
    total_co2 = 0
    total_budget = 0

    for r in results:
        if "error" in r:
            continue
        print(f"  {r['query_id']:<8} {r['collection']:<12} {r['strategy']:<12} {r['algorithm']:<20} "
              f"{r['network_vol_B']:>12.2e} {r['ram_vol_B']:>12.2e} {r['total_time_s']:>12.2e} "
              f"{r['total_co2_kg']:>12.2e} {r['total_budget_euro']:>12.2e}")
        total_time += r["total_time_s"]
        total_co2 += r["total_co2_kg"]
        total_budget += r["total_budget_euro"]

    print("  " + "─" * 112)
    print(f"  {'TOTAL':<8} {'':<12} {'':<12} {'':<20} "
          f"{'':>12} {'':>12} {total_time:>12.2e} {total_co2:>12.2e} {total_budget:>12.2e}")
    print()


def run_simulation(settings):
    """
    Run the full simulation pipeline.

    Parameters
    ----------
    settings : dict — loaded from settings.json
    """
    # 1. Select DB config
    db_name = settings.get("db_config", "DB1")
    stats = settings.get("statistics", {})

    # 2. Build collection definitions for this DB
    db_collections = get_db_config(db_name, stats)

    # 3. Print header
    print_header(settings, db_name, db_collections)

    # 4. Create simulator
    sim = QuerySimulator(settings, db_collections)

    # 5. Process queries
    queries = settings.get("queries", {})
    results = []

    if isinstance(queries, dict):
        for q_id, q_def in queries.items():
            print("\n" + "=" * 65)
            print(f"  🔍 QUERY: {q_id}")
            print(f"     Collection: {q_def.get('collection', '?')}")
            if q_def.get("filters"):
                print(f"     Filters: {q_def['filters']}")
            if q_def.get("projections"):
                print(f"     Projections: {list(q_def['projections'].keys())}")
            if q_def.get("group"):
                print(f"     Aggregation: {q_def['group']}")
            if q_def.get("join"):
                print(f"     Join → {q_def['join'].get('collection', '?')}")
            if q_def.get("frequency", 1) > 1:
                print(f"     Frequency: {q_def['frequency']:,} times")
            print("=" * 65)

            result = sim.calculate_cost(q_id, q_def)
            results.append(result)

    elif isinstance(queries, list):
        for item in queries:
            if isinstance(item, dict):
                for q_id, q_def in item.items():
                    print("\n" + "=" * 65)
                    print(f"  🔍 QUERY: {q_id}")
                    print(f"     Collection: {q_def.get('collection', '?')}")
                    print("=" * 65)

                    result = sim.calculate_cost(q_id, q_def)
                    results.append(result)

    # 6. Summary
    print_summary(results)

    return results


# ── CLI Entry Point ──────────────────────────────────────────
if __name__ == "__main__":
    # Allow optional command-line arg for settings file
    settings_file = sys.argv[1] if len(sys.argv) > 1 else "settings.json"

    try:
        settings = load_settings(settings_file)
    except FileNotFoundError:
        print(f"❌ Settings file '{settings_file}' not found.")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in '{settings_file}': {e}")
        sys.exit(1)

    run_simulation(settings)