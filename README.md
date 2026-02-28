# NoSQL Query Cost Simulator

> **IP Paris — Cloud Data Infrastructure Course Project**

A distributed NoSQL query cost simulator that estimates **time**, **network volume**, **RAM usage**, **CO₂ emissions**, and **budget** for queries on a sharded document database. Supports **filters**, **joins**, **aggregations (GROUP BY)**, and 5 different document models (DB1–DB5).

---

## Repository Structure

```
├── config.py                # Infrastructure constants (bandwidth, RAM speed, CO₂ factors)
├── db_configs.py            # 5 document models (DB1–DB5) with field definitions & sizes
├── schema.py                # Schema utilities (doc sizes, projection sizes)
├── query_simulator.py       # Core cost engine: selectivity, sharding, indexing, joins, aggregation
├── main.py                  # CLI entry point — reads settings.json and prints results
├── app.py                   # Streamlit interactive dashboard
├── settings.json            # Active configuration (DB model + collections + queries)
├── settings_template.jsonc  # Commented reference for all settings fields
├── test_cq.py               # 3 exam queries (CQ1–CQ3) with selectivity annotations
├── optimize_cq.py           # Brute-force optimizer: finds best DB/sharding/index for CQ1–CQ3
└── ProductSchema.json       # Reference JSON schema for Product documents
```

---

## Quick Start

### Prerequisites

```
pip install streamlit
```

### Option 1: Streamlit Dashboard (interactive)

```bash
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser. The sidebar lets you:
- Choose a **DB model** (DB1–DB5)
- Configure **sharding keys** and **indexes** per collection
- Define queries with **filters**, **projections**, **aggregation**, and **joins**
- View real-time cost breakdowns with detailed metrics

### Option 2: CLI via `main.py` (settings-based)

1. Edit `settings.json` (see `settings_template.jsonc` for all available fields)
2. Run:

```bash
python main.py
```

This reads `settings.json` and prints the full cost breakdown for each query.

### Option 3: Run exam queries directly

```bash
python test_cq.py
```

### Option 4: Find optimal configuration

```bash
python optimize_cq.py
```

---

## Settings File Format

See [`settings_template.jsonc`](settings_template.jsonc) for a fully commented reference. The structure is:

```json
{
  "db_config": "DB1",
  "nb_servers": 1000,
  "statistics": {
    "nb_clients": 10000000,
    "nb_products": 100000,
    "nb_order_lines": 4000000000,
    "nb_warehouses": 200,
    "..."
  },
  "Product":   { "nb_values": 100000, "Sharding": "IDP", "index": ["IDP"], "statistics": {} },
  "OrderLine": { "nb_values": 4000000000, "Sharding": "IDC", "index": ["IDC", "IDP"], "statistics": {} },
  "Stock":     { "nb_values": 20000000, "Sharding": "IDP", "index": ["IDW"], "statistics": {} },
  "queries": {
    "q1": {
      "collection": "Product",
      "filters": { "brand": "apple" },
      "projections": { "name": 1, "price": 1 },
      "frequency": 1000,
      "group": { "group_key": "IDP", "aggregations": { "NB": "quantity" } },
      "join": { "collection": "Product", "filters": { "IDP": "$IDP" }, "projections": { "name": 1 } }
    }
  }
}
```

### Query Fields

| Field | Type | Description |
|-------|------|-------------|
| `collection` | string | Target collection (Product, OrderLine, Stock, etc.) |
| `filters` | dict | Key-value filter conditions |
| `projections` | dict | Fields to return (`field: 1`) |
| `frequency` | int | How many times this query runs (multiplier for totals) |
| `group` | dict | Aggregation: `group_key` (GROUP BY field) + `aggregations` (alias → source field) |
| `join` | dict | Nested lookup: `collection`, `filters` (`$field` = outer ref), `projections` |

---

## Document Models (DB1–DB5)

| DB | Structure | Description |
|----|-----------|-------------|
| DB1 | `Prod{[Cat],Supp}, St, Wa, OL, Cl` | All separate, categories+supplier embedded in Product |
| DB2 | `Prod{[Cat],Supp,[St]}, Wa, OL, Cl` | Stock embedded in Product |
| DB3 | `St{Prod{[Cat],Supp}}, Wa, OL, Cl` | Product embedded in Stock |
| DB4 | `St, Wa, OL{Prod{[Cat],Supp}}, Cl` | Product embedded in OrderLine |
| DB5 | `Prod{[Cat],Supp,[OL]}, St, Wa, Cl` | OrderLine embedded in Product |

---

## Exam Queries (CQ1–CQ3)

These queries are defined in `test_cq.py` with their selectivity annotations:

### CQ1 — Simple Filter
```sql
SELECT description FROM Product WHERE categorie = 'Smartphone'
-- sel(cat=Smartphone) = 1/100
```

### CQ2 — Filter + Join
```sql
SELECT OL.Quantity, P.price
FROM OrderLine OL JOIN Product P ON OL.IDP = P.IDP
WHERE IDC = 125 AND Brand = 'Thomson'
-- sel(IDC=125) = 1/10^7
-- sel(brand=Thomson) = 100/10^5
```

### CQ3 — Aggregation + Join
```sql
SELECT P.name, NB
FROM Product P JOIN (
    SELECT S.IDP, SUM(Quantity) AS NB
    FROM Stock GROUP BY S.IDP
) SI ON P.IDP = SI.IDP
WHERE NB > 10000
-- sel(NB > 10000) = 1/100
```

### Results (DB1, 1000 servers)

| Query | Strategy | Algorithm | Servers | nb_outputs | Time (s) | CO₂ (kg) | Budget (€) |
|-------|----------|-----------|---------|------------|----------|----------|------------|
| CQ1 | Broadcast | Full Scan | 1,000 | 1,000 | 4.48 | 0.036 | 0.0049 |
| CQ2 | Unicast | Index Scan (IDC) | 1 | 2,000 | 83.59 | 56.13 | 0.0038 |
| CQ3 | Broadcast | Full Scan | 1,000 | 20,000 | 0.85 | 0.56 | 0.0001 |

---

## Optimization Results

`optimize_cq.py` tests **360 configurations** across all 5 DB models, varying sharding keys and indexes. The optimal configuration for CQ1–CQ3:

### Winner: DB1

| Collection | Sharding | Index |
|------------|----------|-------|
| Product | `IDP` | `[IDP]` |
| OrderLine | `IDC` | `[IDC]` |
| Stock | `IDP` | `[IDP]` |

**Total time: 88.92 s** — DB1 wins because CQ2 (94% of cost) needs OrderLine and Product as separate collections with `IDC` sharding (→ Unicast) and `IDC` index (→ Index Scan).

### All DB Configs Compared

| DB | Best Time (s) | Why |
|----|---------------|-----|
| **DB1** | **88.92** | All separate → best sharding & indexing flexibility |
| DB2 | 91.50 | Stock embedded in Product → slightly larger doc size |
| DB5 | 1,353.81 | OrderLine in Product → loses IDC sharding → Broadcast |
| DB3 | 2,677.79 | Product in Stock → huge join doc size |
| DB4 | 2,891.74 | Product in OrderLine → huge doc + join penalty |

---

## Cost Model

The simulator computes:

| Metric | Formula |
|--------|---------|
| **Network Vol** | `nb_hit_servers × query_size + nb_outputs × output_size` |
| **RAM Vol** | `nb_indexes × 10⁶ + nb_pointers × doc_size` |
| **Time** | `network_vol / bandwidth + ram_vol / ram_speed` |
| **CO₂** | `network_vol × 1.1×10⁻¹¹ + ram_vol × 2.8×10⁻¹¹` |
| **Budget** | `network_vol × 0.011 / 10⁹` |

Key decisions:
- **Unicast vs Broadcast**: filter matches sharding key → 1 server; otherwise → all servers
- **Index Scan vs Full Scan**: filter matches a local index → pointer-based access; otherwise → scan all docs on server
- **Join**: each outer doc triggers a sub-query on the joined collection
- **Aggregation**: GROUP BY reduces `nb_outputs` to the estimated number of distinct groups
