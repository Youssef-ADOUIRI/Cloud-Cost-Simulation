# 🗄️ Big Data Cost Simulator

> **IP Paris — Cloud Computing Course**
>
> A Python-based simulator that estimates the **time**, **CO₂ footprint**, and **monetary cost** of NoSQL queries across five different document-database denormalization strategies (DB1–DB5). Includes a CLI runner (`main.py`), an interactive **Streamlit dashboard** (`app.py`), and a ready-made exam-query test script (`test_cq.py`).

---

## 📁 Project Structure

```
Cloud/
├── config.py                 # Infrastructure constants (bandwidth, CO₂ factors, etc.)
├── db_configs.py             # DB1–DB5 schema definitions & document-size calculations
├── schema.py                 # Projection / document-size helpers
├── query_simulator.py        # Core cost-calculation engine
├── main.py                   # CLI entry-point — runs queries from settings.json
├── app.py                    # Streamlit interactive dashboard
├── test_cq.py                # Exam script — runs CQ1, CQ2, CQ3 and prints results
├── settings.json             # Active simulation config (your working file)
├── settings_template.jsonc   # Annotated reference for settings.json
├── ProductSchema.json        # JSON Schema for the Product document
└── .gitignore
```

---

## 🚀 Prerequisites

| Tool       | Version  | Purpose                                   |
|------------|----------|-------------------------------------------|
| **Python** | ≥ 3.9    | Runtime                                   |
| **pip**    | (bundled)| Package installer                         |
| **Streamlit** | ≥ 1.28 | Interactive dashboard (only for `app.py`) |

> No database is needed — the simulator works entirely with in-memory calculations.

---

## ⚙️ Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/IP_Paris.git
cd IP_Paris/Cloud
```

### 2. (Recommended) Create a virtual environment

```bash
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# Windows (cmd)
.\.venv\Scripts\activate.bat

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install streamlit
```

> `streamlit` is the only external dependency. Every other module (`json`, `math`, `os`, `sys`, `io`, `contextlib`) is part of the Python standard library.

### 4. Create your `settings.json`

```bash
# Copy the annotated template
cp settings_template.jsonc settings.json
```

Then **open `settings.json`** and:

1. **Remove all comment lines** (lines starting with `//`) — plain JSON does not allow comments.
2. Edit DB config, collection parameters, statistics, and queries to match your scenario.

A valid `settings.json` is already provided in the repository with a default configuration, so you can skip this step if you just want to test the project.

---

## ▶️ How to Run

### Option A — CLI mode (`main.py`)

Runs all queries defined in `settings.json` and prints a detailed cost breakdown to the console.

```bash
python main.py
```

You can also pass a custom settings file:

```bash
python main.py my_settings.json
```

**Expected output:**

```
=================================================================
    BIG DATA COST SIMULATOR
=================================================================

  📦 Database Configuration: DB1
     Prod{[Cat],Supp}, St, Wa, OL, Cl

  ── Simulation Parameters ──────────────────────────────
  Nb servers:               1,000
  Nb clients:               10,000,000
  ...

=================================================================
  🔍 QUERY: q1
     Collection: Stock
     ...
=================================================================

  ── Network Metrics ─────────────────────────────────
  ...

  ── Cost & Impact ───────────────────────────────────
  Time = ...
  kgCO₂ = ...
  Budget = ...

=================================================================
    SIMULATION SUMMARY
=================================================================
  Query    Collection   Strategy     Algorithm            ...
  ──────────────────────────────────────────────────────────
  q1       Stock        Broadcast    Index Scan (IDW)     ...
```

---

### Option B — Streamlit dashboard (`app.py`)

An interactive web-based UI where you can tweak parameters, build queries visually, and compare results across all DB configurations.

```bash
streamlit run app.py
```

This opens a browser at `http://localhost:8501` with:

- **Sidebar**: Configure DB config (DB1–DB5), number of servers, statistics, collection sharding/index settings, and build queries with a visual builder or raw JSON.
- **Main panel**: See KPI cards (time, CO₂, budget, hit servers), detailed network & RAM breakdowns with formulas, and a bar-chart comparison across all five DB configurations.

---

### Option C — Exam queries (`test_cq.py`)

Runs the **3 exam questions (CQ1, CQ2, CQ3)** against the query simulator and prints results with a summary table.

```bash
python test_cq.py
```

**The 3 exam queries are:**

| ID   | SQL Equivalent | Description |
|------|----------------|-------------|
| **CQ1** | `SELECT description FROM Product WHERE categorie = 'Smartphone'` | Simple filter — selectivity 1/100 → 1,000 matching products |
| **CQ2** | `SELECT OL.Quantity, P.price FROM OrderLine OL JOIN Product P ON OL.IDP = P.IDP WHERE IDC = 125 AND Brand = 'Thomson'` | Filter + Join — IDC=125 is unicast (sharding key), then join to Product with brand filter |
| **CQ3** | `SELECT P.name, NB FROM Product P JOIN (SELECT S.IDP, SUM(Quantity) AS NB FROM Stock GROUP BY S.IDP) SI ON P.IDP = SI.IDP WHERE NB > 10000` | Aggregation + Join — GROUP BY on Stock, then join Product |

**Expected output:**

```
======================================================================
  RUNNING 3 CQ QUERIES
======================================================================

──────────────────────────────────────────────────────────────────────
  CQ1: { "collection": "Product", "filters": {"categorie": "smartphone"}, ... }
──────────────────────────────────────────────────────────────────────
  ...

======================================================================
  SUMMARY
======================================================================
Query    Strategy     Algo           Servers    nb_outputs    Time(s)    Budget(E)     CO2(kg)
------------------------------------------------------------------------------------------
CQ1      Broadcast    Full Scan         1000         1,000      ...         ...          ...
CQ2      Unicast      Index Scan (IDC)     1           400      ...         ...          ...
CQ3      Broadcast    Index Scan (IDW)  1000       100,000      ...         ...          ...
```

> **Note:** CQ3's `HAVING NB > 10000` post-aggregation filter (selectivity 1/100) is not yet modeled automatically; the join currently receives all 100,000 groups instead of the expected 1,000.

---

## 📐 Query Format Reference (`settings.json`)

All queries live inside the `"queries"` object in `settings.json`. Each key is a unique query ID.

### Minimal query (filter only)

```jsonc
"q1": {
    "collection": "Product",          // Target collection name
    "filters": {                      // Filter conditions (field → value)
        "brand": "apple"
    },
    "projections": {                  // Fields to return (field → 1)
        "name": 1,
        "price": 1
    },
    "frequency": 1000                 // How many times this query is executed
}
```

### Query with a JOIN

```jsonc
"q2": {
    "collection": "Stock",
    "filters": { "IDW": "W1" },
    "projections": { "IDP": 1, "quantity": 1 },
    "frequency": 500,

    "join": {                          // Nested lookup collection
        "collection": "Product",
        "filters": {
            "IDP": "$IDP"             // "$field" = reference from outer query result
        },
        "projections": { "name": 1 }
    }
}
```

### Query with aggregation (GROUP BY)

```jsonc
"q3": {
    "collection": "OrderLine",
    "filters": {},
    "projections": { "IDP": 1, "quantity": 1 },
    "frequency": 100,

    "group": {
        "group_key": "IDP",            // Field to GROUP BY
        "aggregations": {              // alias → source-field for SUM
            "NB": "quantity"           // Produces SUM(quantity) AS NB
        }
    }
}
```

### Query with aggregation + JOIN

```jsonc
"q4": {
    "collection": "OrderLine",
    "filters": {},
    "projections": { "IDP": 1, "quantity": 1 },
    "frequency": 1,

    "group": {
        "group_key": "IDP",
        "aggregations": { "NB": "quantity" }
    },

    "join": {
        "collection": "Product",
        "filters": { "IDP": "$IDP" },  // Join on group key
        "projections": { "name": 1, "price": 1 }
    }
}
```

### Collection settings block

Each collection (Product, OrderLine, Stock, Warehouse, Client) requires its own configuration block:

```jsonc
"Product": {
    "nb_values": 100000,               // Total documents in this collection
    "Sharding": "IDP",                 // Sharding key (string or array for composite)
    "index": ["IDP"],                  // Indexed fields (enables Index Scan)
    "statistics": {                    // Custom selectivity hints: "field_value": "count/total"
        "brand_apple": "50/100000"
    }
}
```

**Key rules:**
- If a query **filters on ALL sharding keys** → **Unicast** (hits 1 server)
- Otherwise → **Broadcast** (hits all servers)
- If a query **filters on an indexed field** → **Index Scan** (reads only matching docs)
- Otherwise → **Full Scan** (reads all docs on each server)

---

## 🧠 Core Code Explained

### 1. Infrastructure Constants — `config.py`

Defines the physical parameters used in every cost calculation:

```python
class Constants:
    # Network bandwidth: 100 MB/s — used to compute transfer time
    BANDWIDTH       = 1.00e+08   # B/s

    # Cost per byte transferred over the network
    NET_PRICE_EURO  = 0.011e-09  # €/B

    # CO₂ emissions per byte transferred
    NET_CO2_KG      = 1.1e-11    # kgCO₂eq/B

    # RAM read bandwidth: 25 GB/s — used to compute local scan time
    RAM_SPEED       = 2.50e+10   # B/s

    # CO₂ emissions per byte read from RAM
    RAM_CO2_KG      = 2.8e-11    # kgCO₂eq/B

    # Fixed size of each index structure
    INDEX_SIZE      = 1_000_000  # 1 MB per index
```

These constants feed into the final cost formulas:
- **Time** = `Network_Vol / BANDWIDTH` + `RAM_Vol / RAM_SPEED`
- **CO₂** = `Network_Vol × NET_CO2_KG` + `RAM_Vol × RAM_CO2_KG`
- **Budget** = `Network_Vol × NET_PRICE_EURO`

---

### 2. Database Configurations — `db_configs.py`

Defines 5 denormalization strategies. The core idea: embedding sub-documents changes
document sizes and which collections exist as top-level entities.

```python
# Field definitions — each field has a type mapped to a byte size
TYPE_SIZES = {
    "integer":     8,
    "number":      8,
    "string":      80,
    "date":        20,
    "long_string": 200,
}

# DB1: Everything separate — Product embeds only Categories + Supplier
# DB2: Stock embedded inside Product  → Product grows, Stock disappears
# DB3: Product embedded inside Stock  → Stock grows, Product disappears
# DB4: Product embedded inside OrderLine → OrderLine grows
# DB5: OrderLine embedded inside Product → Product grows massively
```

The `get_db_config()` function returns a dictionary of collections, each with:
- `doc_size` — bytes per document (computed from field types + embedded sub-docs)
- `fields` — merged field dictionary (base + all embedded fields)
- `nb_docs` — total number of documents
- `embedded_from` — which collections are folded in

```python
def get_db_config(db_name, stats):
    # Example for DB1:
    configs = {
        "Product": {
            "doc_size": product_with_cat_supp(stats),  # ~714 B
            "fields": merged_product_fields,
            "nb_docs": 100_000,
            "embedded_from": ["Category", "Supplier"]
        },
        "Stock": { "doc_size": 120, ... },
        # ... OrderLine, Warehouse, Client
    }
```

---

### 3. Selectivity Estimation — `query_simulator.py`

The simulator estimates how many documents match a query's filters. The logic follows a priority chain:

```python
def estimate_selectivity(self, collection_name, filters):
    # Priority 1: Unique ID filter → exactly 1 document
    #   e.g. Product with IDP=42 → 1 match
    if uid and uid in filters:
        return 1

    # Priority 2: Explicit statistics from settings.json
    #   e.g. "brand_apple": "50/100000" → 50 matches
    stat_key = f"{key}_{value}".lower()  # "brand_apple"
    num, den = stats[stat_key].split('/')  # "50/100000"
    return int(nb_total * (num / den))     # 100000 × 50/100000 = 50

    # Priority 3: Known heuristics for OrderLine, Stock
    #   e.g. OrderLine with IDC filter → 100 orders × 20 products = 2000

    # Priority 4: Sharding key match → nb_total / nb_servers

    # Priority 5: Default fallback → nb_total / nb_servers
```

---

### 4. Cost Calculation Engine — `query_simulator.py`

The `calculate_cost()` method computes network volume, RAM volume, then derives time/CO₂/budget:

```python
def calculate_cost(self, query_id, query_obj):
    # ─── Step 1: Sharding Analysis ───
    # If ALL sharding keys are in the filter → Unicast (1 server)
    # Otherwise → Broadcast (all servers)
    is_sharding_match = all(k in filters for k in sharding_keys)
    nb_hit_servers = 1 if is_sharding_match else self.nb_servers

    # ─── Step 2: Selectivity Estimation ───
    nb_outputs = self.estimate_selectivity(coll_name, filters)

    # ─── Step 3: Network Volume ───
    # = (servers hit × query message size) + (matching docs × output doc size)
    net_vol = nb_hit_servers * query_size + nb_outputs * output_size

    # ─── Step 4: RAM Volume (per working server) ───
    # If index exists for the filter field → read only matching docs
    # If no index → full scan of all docs on that server
    if has_local_index:
        nb_pointers = nb_outputs / nb_hit_servers   # Index Scan
    else:
        nb_pointers = docs_per_server               # Full Scan

    ram_vol = nb_indexes * INDEX_SIZE + nb_pointers * doc_size

    # ─── Step 5: Final Costs ───
    time_s   = net_vol / Constants.BANDWIDTH + ram_vol / Constants.RAM_SPEED
    co2_kg   = net_vol * Constants.NET_CO2_KG + ram_vol * Constants.RAM_CO2_KG
    budget_e = net_vol * Constants.NET_PRICE_EURO
```

---

### 5. Join Handling — `query_simulator.py`

For each document returned by the outer query, a sub-query is sent to the join collection:

```python
def _calculate_join(self, join_obj, nb_outer_docs):
    # Each outer doc triggers one lookup → 1 result expected
    # Network: nb_outer × (hit_servers × query_size + 1 × output_size)
    j_net_vol = nb_outer_docs * (j_hit_servers * j_query_size
                                 + 1 * j_output_size)

    # RAM: nb_outer × (indexes × INDEX_SIZE + pointers × doc_size)
    j_ram_vol = nb_outer_docs * (j_nb_indexes * INDEX_SIZE
                                 + j_pointers * j_doc_size)
```

The join costs are **added** to the outer query costs.

---

### 6. Streamlit Dashboard — `app.py`

The dashboard wraps the same simulation engine in an interactive UI:

```python
# 1. Sidebar collects all parameters
db_name = st.selectbox("Database Configuration", ["DB1", ..., "DB5"])
nb_servers = st.number_input("Number of Servers", value=1000)
# ... statistics, collection settings, query builder

# 2. Build runtime settings from widget values
runtime_settings = {
    "db_config": db_name,
    "nb_servers": nb_servers,
    "statistics": runtime_stats,
    "queries": {selected_q: query_obj},
}

# 3. Run simulation silently (suppress print output)
db_collections = run_silent(get_db_config, db_name, runtime_stats)
sim = QuerySimulator(runtime_settings, db_collections)
result = run_silent(sim.calculate_cost, selected_q, query_obj)

# 4. Display results as metric cards, breakdowns, formulas,
#    and a cross-DB comparison bar chart
```

---

## 📄 License

This project is part of the **IP Paris Cloud Computing** curriculum. It is intended for educational purposes only.
