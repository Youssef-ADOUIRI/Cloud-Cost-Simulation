# ============================================================
# app.py — Streamlit Dashboard for Big Data Cost Simulator
# ============================================================

import streamlit as st
import json
import os
import sys
import io
import contextlib
import math

# ── Fix encoding for Windows ──
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from config import Constants, DefaultStats
from db_configs import (
    get_db_config, DB_LABELS, TYPE_SIZES,
    PRODUCT_FIELDS, CATEGORY_FIELDS, SUPPLIER_FIELDS,
    STOCK_FIELDS, WAREHOUSE_FIELDS, ORDERLINE_FIELDS, CLIENT_FIELDS,
)
from schema import Schema
from query_simulator import QuerySimulator

# ══════════════════════════════════════════════════════════════
# Page Config
# ══════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Big Data Cost Simulator",
    page_icon="🗄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ══════════════════════════════════════════════════════════════
# Custom CSS
# ══════════════════════════════════════════════════════════════
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    .stApp { font-family: 'Inter', sans-serif; }

    /* Header */
    .main-header {
        background: linear-gradient(135deg, #0f0c29 0%, #302b63 50%, #24243e 100%);
        padding: 2rem 2.5rem;
        border-radius: 16px;
        margin-bottom: 1.5rem;
        color: white;
        box-shadow: 0 8px 32px rgba(48, 43, 99, 0.3);
    }
    .main-header h1 { margin: 0; font-size: 2rem; font-weight: 700; letter-spacing: -0.5px; }
    .main-header p { margin: 0.3rem 0 0 0; opacity: 0.7; font-size: 0.95rem; }

    /* Metric cards */
    .metric-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 14px; padding: 1.4rem; text-align: center;
        transition: transform 0.2s, box-shadow 0.2s;
        box-shadow: 0 4px 20px rgba(0,0,0,0.15);
    }
    .metric-card:hover { transform: translateY(-3px); box-shadow: 0 8px 30px rgba(0,0,0,0.25); }
    .metric-card .label { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 1.5px; color: #8b8fa3; margin-bottom: 0.4rem; }
    .metric-card .value { font-size: 1.7rem; font-weight: 700; background: linear-gradient(135deg, #667eea, #764ba2); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .metric-card .unit { font-size: 0.7rem; color: #6c7293; margin-top: 0.2rem; }

    .metric-card.green .value { background: linear-gradient(135deg, #11998e, #38ef7d); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .metric-card.red .value { background: linear-gradient(135deg, #eb3349, #f45c43); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .metric-card.blue .value { background: linear-gradient(135deg, #4facfe, #00f2fe); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .metric-card.orange .value { background: linear-gradient(135deg, #f093fb, #f5576c); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }

    .section-header { font-size: 1.1rem; font-weight: 600; color: #c4c7d4; border-bottom: 2px solid rgba(102, 126, 234, 0.3); padding-bottom: 0.5rem; margin: 1.5rem 0 1rem 0; }

    .info-panel { background: rgba(102, 126, 234, 0.08); border-left: 3px solid #667eea; border-radius: 0 10px 10px 0; padding: 1rem 1.2rem; margin: 0.5rem 0; font-size: 0.88rem; line-height: 1.6; }

    .breakdown-card { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; padding: 1.2rem; margin: 0.5rem 0; }
    .breakdown-card .title { font-size: 0.85rem; font-weight: 600; color: #a5b4fc; margin-bottom: 0.8rem; text-transform: uppercase; letter-spacing: 1px; }
    .breakdown-row { display: flex; justify-content: space-between; padding: 0.35rem 0; border-bottom: 1px solid rgba(255,255,255,0.04); font-size: 0.85rem; }
    .breakdown-row .key { color: #8b8fa3; }
    .breakdown-row .val { color: #e2e5f1; font-weight: 500; font-family: 'JetBrains Mono', monospace; }

    .badge { display: inline-block; padding: 0.25rem 0.75rem; border-radius: 20px; font-size: 0.75rem; font-weight: 600; letter-spacing: 0.5px; }
    .badge-unicast { background: rgba(17, 153, 142, 0.2); color: #38ef7d; border: 1px solid rgba(56, 239, 125, 0.3); }
    .badge-broadcast { background: rgba(235, 51, 73, 0.15); color: #f45c43; border: 1px solid rgba(244, 92, 67, 0.3); }

    .formula-block { background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 1rem 1.2rem; font-family: 'JetBrains Mono', 'Courier New', monospace; font-size: 0.82rem; color: #c4c7d4; line-height: 1.8; margin: 0.5rem 0; white-space: pre-wrap; }

    .db-bar { display: flex; align-items: center; padding: 0.5rem 0; gap: 0.8rem; }
    .db-bar .bar-label { width: 50px; font-weight: 600; font-size: 0.85rem; color: #a5b4fc; }
    .db-bar .bar-track { flex: 1; height: 24px; background: rgba(255,255,255,0.05); border-radius: 6px; overflow: hidden; }
    .db-bar .bar-fill { height: 100%; border-radius: 6px; transition: width 0.5s ease; }
    .db-bar .bar-value { width: 90px; text-align: right; font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; color: #8b8fa3; }

    section[data-testid="stSidebar"] { background: linear-gradient(180deg, #0f0c29 0%, #1a1a2e 100%); }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════
def load_settings(filepath="settings.json"):
    abs_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filepath)
    with open(abs_path, "r", encoding="utf-8") as f:
        return json.load(f)

def fmt(value, unit=""):
    if abs(value) >= 1e9:      return f"{value:.2e}{' ' + unit if unit else ''}"
    elif abs(value) >= 1e6:    return f"{value:,.0f}{' ' + unit if unit else ''}"
    elif abs(value) >= 1000:   return f"{value:,.1f}{' ' + unit if unit else ''}"
    elif abs(value) >= 1:      return f"{value:,.2f}{' ' + unit if unit else ''}"
    else:                      return f"{value:.2e}{' ' + unit if unit else ''}"

def run_silent(func, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return func(*args, **kwargs)

def metric_card(label, value, unit="", color=""):
    cls = f"metric-card {color}" if color else "metric-card"
    return f'<div class="{cls}"><div class="label">{label}</div><div class="value">{value}</div><div class="unit">{unit}</div></div>'

def breakdown_html(title, rows):
    inner = "".join(f'<div class="breakdown-row"><span class="key">{k}</span><span class="val">{v}</span></div>' for k, v in rows)
    return f'<div class="breakdown-card"><div class="title">{title}</div>{inner}</div>'


def _try_cast(val_str):
    """Try to cast a string value to int/float, else keep as string."""
    val_str = val_str.strip()
    if not val_str:
        return ""
    try:
        return int(val_str)
    except ValueError:
        pass
    try:
        return float(val_str)
    except ValueError:
        pass
    return val_str


def kv_builder(prefix, defaults=None, field_options=None):
    """
    Dual-mode key-value editor.
    State managed purely via widget keys — no parallel list.
    """
    if defaults is None:
        defaults = {}
    if field_options is None:
        field_options = []

    count_key = f"_kv_{prefix}_n"

    # ── Initialise from defaults on first render ──
    if count_key not in st.session_state:
        st.session_state[count_key] = len(defaults)
        for i, (k, v) in enumerate(defaults.items()):
            st.session_state[f"{prefix}_k_{i}"] = k
            st.session_state[f"{prefix}_v_{i}"] = str(v)

    # ── Callbacks ──
    def _add():
        idx = st.session_state[count_key]
        st.session_state[f"{prefix}_k_{idx}"] = ""
        st.session_state[f"{prefix}_v_{idx}"] = ""
        st.session_state[count_key] += 1

    def _del(idx):
        n = st.session_state[count_key]
        # shift rows down
        for j in range(idx, n - 1):
            st.session_state[f"{prefix}_k_{j}"] = st.session_state.get(f"{prefix}_k_{j+1}", "")
            st.session_state[f"{prefix}_v_{j}"] = st.session_state.get(f"{prefix}_v_{j+1}", "")
        # remove last
        st.session_state.pop(f"{prefix}_k_{n-1}", None)
        st.session_state.pop(f"{prefix}_v_{n-1}", None)
        st.session_state[count_key] = n - 1

    n = st.session_state[count_key]

    tab_kv, tab_json = st.tabs(["🔧 Builder", "📝 JSON"])

    # ────────────────── Tab 1: Builder ──────────────────
    with tab_kv:
        result = {}
        for i in range(n):
            c1, c2, c3 = st.columns([4, 4, 1])
            with c1:
                if field_options:
                    opts = [""] + field_options
                    new_k = st.selectbox(
                        f"field_{i}", options=opts,
                        key=f"{prefix}_k_{i}",
                        label_visibility="collapsed",
                        format_func=lambda x: x if x else "— select field —",
                    )
                else:
                    new_k = st.text_input(
                        f"key_{i}", key=f"{prefix}_k_{i}",
                        label_visibility="collapsed",
                        placeholder="field name",
                    )
            with c2:
                new_v = st.text_input(
                    f"val_{i}", key=f"{prefix}_v_{i}",
                    label_visibility="collapsed",
                    placeholder="value",
                )
            with c3:
                st.button("✕", key=f"{prefix}_x_{i}",
                          on_click=_del, args=(i,))

            if new_k and new_k.strip():
                result[new_k.strip()] = _try_cast(new_v)

        st.button("➕ Add field", key=f"{prefix}_add", on_click=_add)

    # ────────────────── Tab 2: Raw JSON ──────────────────
    with tab_json:
        current_json = json.dumps(result if result else defaults, indent=2)
        edited = st.text_area("Edit JSON", value=current_json,
                              height=120, key=f"{prefix}_json")
        try:
            parsed = json.loads(edited)
            if isinstance(parsed, dict) and parsed != result:
                # Sync widget keys from JSON
                old_n = st.session_state[count_key]
                for j in range(old_n):
                    st.session_state.pop(f"{prefix}_k_{j}", None)
                    st.session_state.pop(f"{prefix}_v_{j}", None)
                st.session_state[count_key] = len(parsed)
                for j, (k, v) in enumerate(parsed.items()):
                    st.session_state[f"{prefix}_k_{j}"] = k
                    st.session_state[f"{prefix}_v_{j}"] = str(v)
                return parsed
        except json.JSONDecodeError:
            st.error("⚠️ Invalid JSON")

    return result

# Available fields per collection — pulled from the actual definitions in db_configs.py
COLLECTION_FIELDS = {
    "Product":   list(PRODUCT_FIELDS.keys()),
    "Categories": list(CATEGORY_FIELDS.keys()),
    "Supplier":  list(SUPPLIER_FIELDS.keys()),
    "Stock":     list(STOCK_FIELDS.keys()),
    "Warehouse": list(WAREHOUSE_FIELDS.keys()),
    "OrderLine": list(ORDERLINE_FIELDS.keys()),
    "Client":    list(CLIENT_FIELDS.keys()),
}
ALL_COLLECTIONS = list(COLLECTION_FIELDS.keys())


# ══════════════════════════════════════════════════════════════
# Load defaults from settings.json
# ══════════════════════════════════════════════════════════════
settings = load_settings()
stats = settings.get("statistics", {})


# ══════════════════════════════════════════════════════════════
# Sidebar
# ══════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("## ⚙️ Configuration")

    # ── DB Config ──
    db_options = list(DB_LABELS.keys())
    current_db = settings.get("db_config", "DB1")
    db_idx = db_options.index(current_db) if current_db in db_options else 0
    db_name = st.selectbox("Database Configuration", db_options, index=db_idx,
                           format_func=lambda x: f"{x} — {DB_LABELS[x]}")

    st.markdown("---")

    # ── Infrastructure ──
    st.markdown("##### 🖥️ Infrastructure")
    nb_servers = st.number_input("Number of Servers", value=settings.get("nb_servers", 1000), min_value=1, step=100)

    st.markdown("---")

    # ── Statistics ──
    st.markdown("##### 📊 Statistics")
    nb_clients = st.number_input("Clients", value=stats.get("nb_clients", DefaultStats.NB_CLIENTS), step=1000000)
    nb_products = st.number_input("Products", value=stats.get("nb_products", DefaultStats.NB_PRODUCTS), step=10000)
    nb_order_lines = st.number_input("Order Lines", value=stats.get("nb_order_lines", DefaultStats.NB_ORDER_LINES), step=100000000)
    nb_warehouses = st.number_input("Warehouses", value=stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES), step=10)
    nb_stock_per_product = st.number_input("Stock/Product", value=stats.get("nb_stock_per_product", DefaultStats.NB_STOCK_PER_PRODUCT), step=10)

    st.markdown("---")

    # ══════════════════════════════════════════════════════════
    # ── Collection Settings (Sharding + Indexes) ──
    # ══════════════════════════════════════════════════════════
    st.markdown("##### 🔑 Collection Settings")
    st.caption("Configure sharding keys and indexes for each collection")

    coll_settings_dict = {}
    for coll in ALL_COLLECTIONS:
        coll_defaults = settings.get(coll, {})
        fields = COLLECTION_FIELDS[coll]
        default_nb_values = coll_defaults.get("nb_values", 0)

        with st.expander(f"📁 {coll}", expanded=False):
            # nb_values
            c_nb_values = st.number_input(
                f"nb_values", value=default_nb_values,
                min_value=0, step=1000, key=f"{coll}_nb_values"
            )

            # Sharding key — can be single or composite
            default_sharding = coll_defaults.get("Sharding", "")
            if isinstance(default_sharding, list):
                default_sharding_list = default_sharding
            elif default_sharding:
                default_sharding_list = [default_sharding]
            else:
                default_sharding_list = []

            # Filter to only valid defaults
            valid_defaults = [f for f in default_sharding_list if f in fields]

            c_sharding = st.multiselect(
                f"Sharding Key(s)",
                options=fields,
                default=valid_defaults,
                key=f"{coll}_sharding"
            )

            # Index fields
            default_index = coll_defaults.get("index", [])
            valid_idx_defaults = [f for f in default_index if f in fields]

            c_index = st.multiselect(
                f"Index Fields",
                options=fields,
                default=valid_idx_defaults,
                key=f"{coll}_index"
            )

            # Build the settings entry
            sharding_val = c_sharding if len(c_sharding) != 1 else c_sharding[0]
            coll_settings_dict[coll] = {
                "nb_values": c_nb_values,
                "Sharding": sharding_val if sharding_val else "",
                "index": c_index,
                "statistics": coll_defaults.get("statistics", {}),
            }

    st.markdown("---")

    # ══════════════════════════════════════════════════════════
    # ── Query Definition ──
    # ══════════════════════════════════════════════════════════
    st.markdown("##### 🔍 Query Definition")

    queries = settings.get("queries", {})
    query_ids = list(queries.keys())
    selected_q = st.selectbox("Select Query", query_ids if query_ids else ["q1"])
    q_def = queries.get(selected_q, {})

    q_collection = st.selectbox("Collection", ALL_COLLECTIONS,
                                 index=ALL_COLLECTIONS.index(q_def.get("collection", "Product"))
                                 if q_def.get("collection", "Product") in ALL_COLLECTIONS else 0)

    q_frequency = st.number_input("Frequency", value=q_def.get("frequency", 1), min_value=1, step=100)

    # Get fields for the selected collection
    q_fields = COLLECTION_FIELDS.get(q_collection, [])

    # ── Filters ──
    st.markdown("**Filters**")
    q_filters = kv_builder("q_filters", q_def.get("filters", {}), field_options=q_fields)
    # ── Projections ──
    st.markdown("**Projections**")
    q_proj = kv_builder("q_proj", q_def.get("projections", {}), field_options=q_fields)

    # Group (Aggregation)
    has_group = st.checkbox("Has Aggregation?", value="group" in q_def)
    if has_group:
        group_def = q_def.get("group", {})
        st.markdown("**Group Key** _(field to GROUP BY)_")
        g_key_opts = [""] + q_fields
        g_default = group_def.get("group_key", "")
        g_idx = g_key_opts.index(g_default) if g_default in g_key_opts else 0
        q_group_key = st.selectbox("Group Key", g_key_opts, index=g_idx,
                                   key="q_group_key",
                                   label_visibility="collapsed",
                                   format_func=lambda x: x if x else "— select field —")
        st.markdown("**Aggregations** _(alias → source field)_")
        q_aggs = kv_builder("q_aggs", group_def.get("aggregations", {}), field_options=q_fields)

    # Join
    has_join = st.checkbox("Has Join?", value="join" in q_def)
    join_def = q_def.get("join", {})
    if has_join:
        j_collection = st.selectbox("Join Collection", ALL_COLLECTIONS,
                                     index=ALL_COLLECTIONS.index(join_def.get("collection", "Product"))
                                     if join_def.get("collection", "Product") in ALL_COLLECTIONS else 0,
                                     key="join_coll")
        j_fields = COLLECTION_FIELDS.get(j_collection, [])
        st.markdown("**Join Filters**")
        j_filters = kv_builder("j_filters", join_def.get("filters", {}), field_options=j_fields)
        st.markdown("**Join Projections**")
        j_proj = kv_builder("j_proj", join_def.get("projections", {}), field_options=j_fields)


# ══════════════════════════════════════════════════════════════
# Build runtime settings
# ══════════════════════════════════════════════════════════════
runtime_stats = {
    "nb_clients": nb_clients,
    "nb_products": nb_products,
    "nb_order_lines": nb_order_lines,
    "nb_warehouses": nb_warehouses,
    "nb_stock_per_product": nb_stock_per_product,
    "avg_categories": stats.get("avg_categories", DefaultStats.AVG_CATEGORIES),
    "nb_brands": stats.get("nb_brands", DefaultStats.NB_BRANDS),
    "nb_dates": stats.get("nb_dates", DefaultStats.NB_DATES),
}

query_obj = {
    "collection": q_collection,
    "filters": q_filters,
    "projections": q_proj,
    "frequency": q_frequency,
}

if has_group:
    query_obj["group"] = {
        "group_key": q_group_key,
        "aggregations": q_aggs,
    }

if has_join:
    query_obj["join"] = {
        "collection": j_collection,
        "filters": j_filters,
        "projections": j_proj,
    }

# Build full settings with interactive collection settings
runtime_settings = {
    "db_config": db_name,
    "nb_servers": nb_servers,
    "statistics": runtime_stats,
    "queries": {selected_q: query_obj},
}
# Inject the interactive collection settings
for coll, coll_cfg in coll_settings_dict.items():
    runtime_settings[coll] = coll_cfg


# ══════════════════════════════════════════════════════════════
# Run Simulation
# ══════════════════════════════════════════════════════════════
db_collections = run_silent(get_db_config, db_name, runtime_stats)
sim = QuerySimulator(runtime_settings, db_collections)
result = run_silent(sim.calculate_cost, selected_q, query_obj)
print("="*100)
print("Query Object: ", json.dumps(query_obj, indent=4))
print("-"*100)
print("Result: ", json.dumps(result, indent=4))
print("="*100)


# ══════════════════════════════════════════════════════════════
# Main Layout
# ══════════════════════════════════════════════════════════════

# Header
st.markdown("""
<div class="main-header">
    <h1>🗄️ Big Data Cost Simulator</h1>
    <p>Interactive analysis of query costs across distributed database configurations</p>
</div>
""", unsafe_allow_html=True)

# ── Active Settings Summary ──
st.markdown(f'<div class="section-header">📦 Database: {db_name} — {DB_LABELS[db_name]}</div>', unsafe_allow_html=True)

# Show active sharding/index config as a quick summary
shard_summary = []
for coll in ALL_COLLECTIONS:
    cfg = coll_settings_dict[coll]
    sk = cfg["Sharding"]
    if isinstance(sk, list):
        sk_str = ", ".join(sk) if sk else "—"
    else:
        sk_str = sk if sk else "—"
    idx_str = ", ".join(cfg["index"]) if cfg["index"] else "—"
    shard_summary.append({
        "Collection": coll,
        "Nb Values": f"{cfg['nb_values']:,}",
        "Sharding Key(s)": sk_str,
        "Index Fields": idx_str,
    })

with st.expander("🔑 Active Collection Settings", expanded=True):
    st.table(shard_summary)

# ── Collection sizes table ──
col_data = []
for name, info in db_collections.items():
    doc_sz = info["doc_size"]
    nb_docs = info.get("nb_docs", 0)
    coll_sz = nb_docs * doc_sz
    embedded = info.get("embedded_from", [])
    col_data.append({
        "Collection": name,
        "Doc Size (B)": f"{doc_sz:,}",
        "Nb Docs": f"{nb_docs:,}",
        "Collection Size": fmt(coll_sz, "B"),
        "Embeds": ", ".join(embedded) if embedded else "—",
    })

with st.expander("📋 Collection Overview", expanded=False):
    st.table(col_data)

# ══════════════════════════════════════════════════════════════
# Query Results
# ══════════════════════════════════════════════════════════════
if "error" in result:
    st.error(f"❌ Simulation error: {result['error']}")
else:
    st.markdown(f'<div class="section-header">🔍 Query: {selected_q}</div>', unsafe_allow_html=True)

    strategy = result["strategy"]
    badge_cls = "badge-unicast" if strategy == "Unicast" else "badge-broadcast"

    st.markdown(f"""
    <div class="info-panel">
        <strong>Collection:</strong> {result['collection']} &nbsp;|&nbsp;
        <strong>Strategy:</strong> <span class="badge {badge_cls}">{strategy}</span> &nbsp;|&nbsp;
        <strong>Algorithm:</strong> {result['algorithm']} &nbsp;|&nbsp;
        <strong>Frequency:</strong> {q_frequency:,}×
    </div>
    """, unsafe_allow_html=True)

    # ── KPIs ──
    st.markdown("")
    k1, k2, k3, k4 = st.columns(4)
    with k1: st.markdown(metric_card("Total Time", fmt(result["total_time_s"]), "seconds", "blue"), unsafe_allow_html=True)
    with k2: st.markdown(metric_card("Total CO₂", fmt(result["total_co2_kg"]), "kgCO₂eq", "green"), unsafe_allow_html=True)
    with k3: st.markdown(metric_card("Total Budget", fmt(result["total_budget_euro"]), "€", "orange"), unsafe_allow_html=True)
    with k4: st.markdown(metric_card("Hit Servers", f"{result['nb_hit_servers']:,}", f"of {nb_servers:,}", "red"), unsafe_allow_html=True)
    st.markdown("")

    # ── Detailed Breakdown ──
    left_col, right_col = st.columns(2)
    net_vol = result["network_vol_B"]
    ram_vol = result["ram_vol_B"]

    with left_col:
        st.markdown(breakdown_html("🌐 Network Breakdown", [
            ("Sharding key", result.get("_sharding_key", "—")),
            ("Hit servers", f"{result['nb_hit_servers']:,}"),
            ("Query size", fmt(result.get("_query_size", 0), "B")),
            ("Nb outputs", f"{result['nb_outputs']:,}"),
            ("Output size", fmt(result.get("_output_size", 0), "B")),
            ("Network Volume", fmt(net_vol, "B")),
        ]), unsafe_allow_html=True)

        st.markdown(f"""
        <div class="formula-block">
<b>Network Vol</b> = hit_servers × query_size + nb_outputs × output_size
            = {result['nb_hit_servers']:,} × {result.get('_query_size',0):,} + {result['nb_outputs']:,} × {result.get('_output_size',0):,}
            = {net_vol:,.0f} B

<b>Time</b>  = Net_Vol / BW + RAM_Vol / RAM_Speed
       = {net_vol:.2e} / {Constants.BANDWIDTH:.2e} + {ram_vol:.2e} / {Constants.RAM_SPEED:.2e}
       = {result['time_s']:.2e} s

<b>× frequency ({q_frequency:,})</b> = {result['total_time_s']:.2e} s
        </div>
        """, unsafe_allow_html=True)

    with right_col:
        nb_pointers = result.get("_nb_pointers", 0)
        doc_size = result.get("_doc_size", 0)
        nb_indexes = result.get("_nb_indexes", 0)

        st.markdown(breakdown_html("💾 RAM Breakdown", [
            ("Nb indexes", str(nb_indexes)),
            ("Index fields", ", ".join(result.get("_indexes", [])) or "—"),
            ("Local index used", f"Yes ({result.get('_local_index_field', '')})" if result.get("_has_local_index") else "No → Full scan"),
            ("Docs per server", fmt(result.get("_docs_per_server", 0))),
            ("Nb pointers/server", fmt(nb_pointers)),
            ("Doc size", fmt(doc_size, "B")),
            ("RAM Volume", fmt(ram_vol, "B")),
        ]), unsafe_allow_html=True)

        st.markdown(f"""
        <div class="formula-block">
<b>RAM Vol</b> = nb_indexes × INDEX_SIZE + nb_pointers × doc_size
         = {nb_indexes} × {Constants.INDEX_SIZE:,} + {nb_pointers:,.2f} × {doc_size:,}
         = {ram_vol:,.0f} B

<b>CO₂</b>    = Net_Vol × {Constants.NET_CO2_KG:.1e} + RAM_Vol × {Constants.RAM_CO2_KG:.1e}
       = {result['co2_kg']:.2e} kgCO₂eq

<b>× frequency ({q_frequency:,})</b> = {result['total_co2_kg']:.2e} kgCO₂eq
        </div>
        """, unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════
    # DB Configuration Comparison
    # ══════════════════════════════════════════════════════════
    st.markdown('<div class="section-header">📊 Compare Across All DB Configurations</div>', unsafe_allow_html=True)

    comparison_results = {}
    for db_key in DB_LABELS:
        try:
            db_colls = run_silent(get_db_config, db_key, runtime_stats)
            s = QuerySimulator({**runtime_settings, "db_config": db_key}, db_colls)
            res = run_silent(s.calculate_cost, selected_q, query_obj)
            if "error" not in res:
                comparison_results[db_key] = res
        except Exception:
            pass

    if comparison_results:
        metrics_to_compare = [
            ("⏱️ Total Time (s)", "total_time_s", ["#667eea", "#764ba2", "#f093fb", "#f5576c", "#feca57"]),
            ("🌿 Total CO₂ (kg)", "total_co2_kg", ["#11998e", "#38ef7d", "#a8ff78", "#78ffd6", "#a6f5d2"]),
            ("💰 Total Budget (€)", "total_budget_euro", ["#4facfe", "#00f2fe", "#43e97b", "#fa709a", "#fee140"]),
        ]

        for metric_name, metric_key, colors in metrics_to_compare:
            values = {k: v[metric_key] for k, v in comparison_results.items()}
            max_val = max(values.values()) if values else 1

            st.markdown(f"**{metric_name}**")
            for i, (db_key, val) in enumerate(values.items()):
                pct = (val / max_val * 100) if max_val > 0 else 0
                color = colors[i % len(colors)]
                arrow = "→ " if db_key == db_name else ""
                st.markdown(f"""
                <div class="db-bar">
                    <div class="bar-label">{arrow}{db_key}</div>
                    <div class="bar-track">
                        <div class="bar-fill" style="width: {pct}%; background: {color};"></div>
                    </div>
                    <div class="bar-value">{val:.2e}</div>
                </div>
                """, unsafe_allow_html=True)
            st.markdown("")

        with st.expander("📋 Full Comparison Table", expanded=False):
            table_data = []
            for db_key, res in comparison_results.items():
                table_data.append({
                    "DB": db_key,
                    "Schema": DB_LABELS[db_key],
                    "Strategy": res["strategy"],
                    "Algorithm": res["algorithm"],
                    "Net Vol (B)": f"{res['network_vol_B']:.2e}",
                    "RAM Vol (B)": f"{res['ram_vol_B']:.2e}",
                    "Time (s)": f"{res['total_time_s']:.2e}",
                    "CO₂ (kg)": f"{res['total_co2_kg']:.2e}",
                    "Budget (€)": f"{res['total_budget_euro']:.2e}",
                })
            st.table(table_data)

    # ── Raw output ──
    print(f"Query Object: {json.dumps(query_obj, indent=4)}")
    with st.expander("🖨️ Raw Console Output", expanded=False):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            sim2 = QuerySimulator(runtime_settings, db_collections)
            sim2.calculate_cost(selected_q, query_obj)
        st.code(buf.getvalue(), language="text")
