"""
Test the 3 exam queries (CQ1, CQ2, CQ3) against the query simulator.

CQ1: SELECT description FROM Product WHERE categorie = 'Smartphone'
     sel(cat=Smartphone) = 1/100

CQ2: SELECT OL.Quantity, P.price
     FROM OrderLine OL JOIN Product P ON OL.IDP = P.IDP
     WHERE IDC = 125 AND Brand = 'Thomson'
     sel(IDC=125) = 1/10^7   →  ~400 order lines
     sel(brand=Thomson) = 100/10^5

CQ3: SELECT P.name, NB
     FROM Product P JOIN (
         SELECT S.IDP, SUM(Quantity) AS NB FROM Stock GROUP BY S.IDP
     ) SI ON P.IDP = SI.IDP
     WHERE NB > 10000
     sel(NB>10000) = 1/100
"""

import json
from db_configs import get_db_config
from query_simulator import QuerySimulator

# ── Statistics ────────────────────────────────────────────────
stats = {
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

db = get_db_config("DB1", stats)

# ── Collection settings ──────────────────────────────────────
settings = {
    "db_config": "DB2",
    "nb_servers": 1000,

    "Product": {
        "nb_values": 100_000,
        "Sharding": "IDP",
        "index": ["IDP"],
        "statistics": {
            # CQ1: 1/100 → 1000 products in "Smartphone" category
            "categorie_smartphone": "1000/100000",
            # CQ2: 100 Thomson products
            "brand_thomson": "100/100000",
        },
    },
    "OrderLine": {
        "nb_values": 4_000_000_000,
        "Sharding": "IDC",
        "index": ["IDC", "IDP"],
        "statistics": {},
    },
    "Stock": {
        "nb_values": 20_000_000,      # 100K products × 200 warehouses
        "Sharding": "IDP",
        "index": ["IDW"],
        "statistics": {},
    },
    "Warehouse": {
        "nb_values": 200,
        "Sharding": "IDW",
        "index": ["IDW"],
        "statistics": {},
    },
    "Client": {
        "nb_values": 10_000_000,
        "Sharding": "IDC",
        "index": ["IDC"],
        "statistics": {},
    },
}

sim = QuerySimulator(settings, db)

# ══════════════════════════════════════════════════════════════
# CQ1 — Simple filter on Product
# SELECT description FROM Product WHERE categorie = 'Smartphone'
# sel(cat=Smartphone) = 1/100  →  100K × 1/100 = 1,000 docs
# ══════════════════════════════════════════════════════════════
cq1 = {
    "collection": "Product",
    "filters": {"categorie": "smartphone"},     # matches stat key "categorie_smartphone"
    "projections": {"description": 1},
    "frequency": 1000,
}

# ══════════════════════════════════════════════════════════════
# CQ2 — OrderLine + JOIN Product
# SELECT OL.Quantity, P.price
# FROM OrderLine OL JOIN Product P ON OL.IDP = P.IDP
# WHERE IDC = 125 AND Brand = 'Thomson'
#
# Step 1: OrderLine with IDC=125
#   sel(IDC=125) = 1/10^7  →  4×10^9 / 10^7 = 400 order lines
#   (IDC is the sharding key → Unicast, 1 server)
#
# Step 2: For each of those 400 OLs, join Product on IDP
#   with brand='Thomson' filter on Product
#   sel(brand=Thomson) = 100/10^5  →  100 products
#   But combined with IDP match → likely 1 product per IDP
# ══════════════════════════════════════════════════════════════
cq2 = {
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

# ══════════════════════════════════════════════════════════════
# CQ3 — Aggregation on Stock + JOIN Product
# SELECT P.name, NB
# FROM Product P JOIN (
#     SELECT S.IDP, SUM(Quantity) AS NB
#     FROM Stock GROUP BY S.IDP
# ) SI ON P.IDP = SI.IDP
# WHERE NB > 10000
#
# Step 1: Stock GROUP BY IDP
#   → distinct IDP values = 100,000 (NB_PRODUCTS)
#   → output = {IDP, NB}
#
# Step 2: Post-aggregation filter NB > 10000
#   sel(NB>10000) = 1/100 → 100,000 / 100 = 1,000 groups
#   (modeled via nb_outputs override, see note below)
#
# Step 3: Join Product on IDP → 1,000 lookups
# ══════════════════════════════════════════════════════════════
cq3 = {
    "collection": "Stock",
    "filters": {},
    "projections": {"IDP": 1, "quantity": 1},
    "frequency": 1,
    "group": {
        "group_key": "IDP",
        "aggregations": {"NB": "quantity"},
    },
    "join": {
        "collection": "Product",
        "filters": {"IDP": "$IDP"},
        "projections": {"name": 1},
    },
}

# ══════════════════════════════════════════════════════════════
# Run all queries
# ══════════════════════════════════════════════════════════════
queries = {"CQ1": cq1, "CQ2": cq2, "CQ3": cq3}

print("\n" + "=" * 70)
print("  RUNNING 3 CQ QUERIES")
print("=" * 70)

results = {}
for qid, qobj in queries.items():
    print(f"\n{'─' * 70}")
    print(f"  {qid}: {json.dumps(qobj, indent=2)}")
    print(f"{'─' * 70}")
    r = sim.calculate_cost(qid, qobj)
    results[qid] = r
    print(f"\n  ➤ Result: {json.dumps(r, indent=2, default=str)}")

# ── Summary table ─────────────────────────────────────────────
print("\n\n" + "=" * 70)
print("  SUMMARY")
print("=" * 70)
print(f"{'Query':<8} {'Strategy':<12} {'Algo':<14} {'Servers':>8} {'nb_outputs':>12} "
      f"{'Time(s)':>10} {'Budget(E)':>12} {'CO2(kg)':>10}")
print("-" * 90)
for qid, r in results.items():
    if "error" in r:
        print(f"{qid:<8} ERROR: {r['error']}")
        continue
    print(f"{qid:<8} {r['strategy']:<12} {r['algorithm']:<14} {r['nb_hit_servers']:>8} "
          f"{r['nb_outputs']:>12,} {r['time_s']:>10.3f} {r['budget_euro']:>12.6f} "
          f"{r['co2_kg']:>10.4f}")

print("\n" + "=" * 70)
print("  NOTE on CQ3: The HAVING clause (NB > 10000, sel=1/100) is not yet")
print("  modeled automatically. The join currently receives all 100K groups.")
print("  To model HAVING, nb_outputs should be further reduced to 1,000.")
print("=" * 70)
