# ============================================================
# db_configs.py — Database Configurations DB1–DB5
# ============================================================
#
# Notation:
#   A{B}   → B is embedded inside A (sub-document)
#   [X]    → X is an array of sub-documents
#   A, B   → A and B are separate top-level collections
#
# The 5 collections are: Product (Prod), Stock (St),
# Warehouse (Wa), OrderLine (OL), Client (Cl)
#
# Each product embeds: categories [Cat] (array) + supplier (Supp)
# ============================================================

from config import Constants, DefaultStats

# ── Base field definitions (types → sizes in bytes) ──────────
TYPE_SIZES = {
    "integer":     8,
    "number":      8,
    "string":      80,
    "date":        20,
    "long_string": 200,
}

# ── Raw field definitions per collection ─────────────────────

PRODUCT_FIELDS = {
    "IDP": "integer", "name": "string", "price": "number",
    "brand": "string", "description": "long_string", "image_url": "string",
    "categories": "array",
}

CATEGORY_FIELDS = {
    "title": "string",
}

SUPPLIER_FIELDS = {
    "IDS": "integer", "name": "string", "SIRET": "integer",
    "headOffice": "string", "Revenue": "integer",
}

STOCK_FIELDS = {
    "IDP": "integer", "IDW": "integer",
    "quantity": "integer", "location": "string",
}

WAREHOUSE_FIELDS = {
    "IDW": "integer", "address": "string", "capacity": "integer",
}

ORDERLINE_FIELDS = {
    "IDC": "integer", "IDP": "integer", "date": "date",
    "quantity": "integer", "deliveryDate": "date",
    "comment": "long_string", "grade": "integer",
}

CLIENT_FIELDS = {
    "IDC": "integer", "ln": "string", "fn": "string",
    "address": "string", "nationality": "string",
    "birthDate": "date", "email": "string",
}


def _field_size(fields):
    """Sum of (value_size + key_overhead) for each field."""
    return sum(TYPE_SIZES.get(t, 8) + Constants.KEY_OVERHEAD for t in fields.values())


def _category_size():
    return _field_size(CATEGORY_FIELDS)


def _supplier_size():
    return _field_size(SUPPLIER_FIELDS)


def _product_base_size():
    return _field_size(PRODUCT_FIELDS)


# ── Composed document sizes (depend on avg_categories) ───────

def product_with_cat_supp(stats):
    """Prod{[Cat], Supp}"""
    avg_cat = stats.get("avg_categories", 2)
    return _product_base_size() + avg_cat * _category_size() + _supplier_size()


def stock_base():
    return _field_size(STOCK_FIELDS)


def warehouse_base():
    return _field_size(WAREHOUSE_FIELDS)


def orderline_base():
    return _field_size(ORDERLINE_FIELDS)


def client_base():
    return _field_size(CLIENT_FIELDS)


# ==============================================================
# DB CONFIG DEFINITIONS
# ==============================================================
# Each config returns a dict of collection_name → info dict:
#   { "doc_size": int,
#     "fields": {...},
#     "embedded_from": [list of source collections merged in] }
#
# The "fields" dict is the UNION of all fields (base + embedded)
# so projection-size lookups work correctly.
# ==============================================================

def _merge_fields(*field_dicts):
    merged = {}
    for d in field_dicts:
        merged.update(d)
    return merged


def get_db_config(db_name, stats):
    """
    Return collection definitions for the chosen DB config.

    Parameters
    ----------
    db_name : str   — "DB1" through "DB5"
    stats   : dict  — must contain at minimum: avg_categories,
                       nb_stock_per_product, nb_ol_per_product
    """
    avg_cat = stats.get("avg_categories", 2)
    nb_stock_per_product = stats.get("nb_stock_per_product", 200)
    nb_ol_per_product = stats.get("nb_ol_per_product", 40000)

    # Product with embedded Cat + Supp (common to all DBs)
    prod_cat_supp_size = product_with_cat_supp(stats)
    prod_cat_supp_fields = _merge_fields(PRODUCT_FIELDS, SUPPLIER_FIELDS, CATEGORY_FIELDS)

    configs = {}

    if db_name == "DB1":
        # Prod{[Cat],Supp}, St, Wa, OL, Cl
        configs = {
            "Product":   {"doc_size": prod_cat_supp_size,
                          "fields": prod_cat_supp_fields,
                          "nb_docs": stats.get("nb_products", DefaultStats.NB_PRODUCTS),
                          "embedded_from": ["Category", "Supplier"]},
            "Stock":     {"doc_size": stock_base(),
                          "fields": STOCK_FIELDS, 
                          "nb_docs": stats.get("nb_stock", DefaultStats.NB_STOCK),
                          "embedded_from": []},
            "Warehouse": {"doc_size": warehouse_base(),
                          "fields": WAREHOUSE_FIELDS, 
                          "nb_docs": stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES),
                          "embedded_from": []},
            "OrderLine": {"doc_size": orderline_base(),
                          "fields": ORDERLINE_FIELDS, 
                          "nb_docs": stats.get("nb_order_lines", DefaultStats.NB_ORDER_LINES),
                          "embedded_from": []},
            "Client":    {"doc_size": client_base(),
                          "fields": CLIENT_FIELDS, 
                          "nb_docs": stats.get("nb_clients", DefaultStats.NB_CLIENTS),
                          "embedded_from": []},
        }

    elif db_name == "DB2":
        # Prod{[Cat],Supp,[St]}, Wa, OL, Cl
        # Stock is embedded as array inside Product
        prod_db2_size = prod_cat_supp_size + nb_stock_per_product * stock_base()
        prod_db2_fields = _merge_fields(prod_cat_supp_fields, STOCK_FIELDS)
        configs = {
            "Product":   {"doc_size": prod_db2_size,
                          "fields": prod_db2_fields,
                          "nb_docs": stats.get("nb_products", DefaultStats.NB_PRODUCTS),
                          "embedded_from": ["Category", "Supplier", "Stock"]},
            "Warehouse": {"doc_size": warehouse_base(),
                          "fields": WAREHOUSE_FIELDS, 
                          "nb_docs": stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES),
                          "embedded_from": []},
            "OrderLine": {"doc_size": orderline_base(),
                          "fields": ORDERLINE_FIELDS, 
                          "nb_docs": stats.get("nb_order_lines", DefaultStats.NB_ORDER_LINES),
                          "embedded_from": []},
            "Client":    {"doc_size": client_base(),
                          "fields": CLIENT_FIELDS, 
                          "nb_docs": stats.get("nb_clients", DefaultStats.NB_CLIENTS),
                          "embedded_from": []},
        }

    elif db_name == "DB3":
        # St{Prod{[Cat],Supp}}, Wa, OL, Cl
        # Product embedded inside Stock
        stock_db3_size = stock_base() + prod_cat_supp_size
        stock_db3_fields = _merge_fields(STOCK_FIELDS, prod_cat_supp_fields)
        configs = {
            "Stock":     {"doc_size": stock_db3_size,
                          "fields": stock_db3_fields,
                          "nb_docs": stats.get("nb_stock", DefaultStats.NB_STOCK),
                          "embedded_from": ["Product", "Category", "Supplier"]},
            "Warehouse": {"doc_size": warehouse_base(),
                          "fields": WAREHOUSE_FIELDS, 
                          "nb_docs": stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES),
                          "embedded_from": []},
            "OrderLine": {"doc_size": orderline_base(),
                          "fields": ORDERLINE_FIELDS, 
                          "nb_docs": stats.get("nb_order_lines", DefaultStats.NB_ORDER_LINES),
                          "embedded_from": []},
            "Client":    {"doc_size": client_base(),
                          "fields": CLIENT_FIELDS, 
                          "nb_docs": stats.get("nb_clients", DefaultStats.NB_CLIENTS),
                          "embedded_from": []},
        }

    elif db_name == "DB4":
        # St, Wa, OL{Prod{[Cat],Supp}}, Cl
        # Product embedded inside OrderLine
        ol_db4_size = orderline_base() + prod_cat_supp_size
        ol_db4_fields = _merge_fields(ORDERLINE_FIELDS, prod_cat_supp_fields)
        configs = {
            "Stock":     {"doc_size": stock_base(),
                          "fields": STOCK_FIELDS, 
                          "nb_docs": stats.get("nb_stock", DefaultStats.NB_STOCK),
                          "embedded_from": []},
            "Warehouse": {"doc_size": warehouse_base(),
                          "fields": WAREHOUSE_FIELDS,
                          "nb_docs": stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES),
                          "embedded_from": []},
            "OrderLine": {"doc_size": ol_db4_size,
                          "fields": ol_db4_fields,
                          "nb_docs": stats.get("nb_order_lines", DefaultStats.NB_ORDER_LINES),
                          "embedded_from": ["Product", "Category", "Supplier"]},
            "Client":    {"doc_size": client_base(),
                          "fields": CLIENT_FIELDS,
                          "nb_docs": stats.get("nb_clients", DefaultStats.NB_CLIENTS),
                          "embedded_from": []},
        }

    elif db_name == "DB5":
        # Prod{[Cat],Supp,[OL]}, St, Wa, Cl
        # OrderLines embedded as array inside Product
        prod_db5_size = prod_cat_supp_size + nb_ol_per_product * orderline_base()
        prod_db5_fields = _merge_fields(prod_cat_supp_fields, ORDERLINE_FIELDS)
        configs = {
            "Product":   {"doc_size": prod_db5_size,
                          "fields": prod_db5_fields,
                          "nb_docs": stats.get("nb_products", DefaultStats.NB_PRODUCTS),
                          "embedded_from": ["Category", "Supplier", "OrderLine"]},
            "Stock":     {"doc_size": stock_base(),
                          "fields": STOCK_FIELDS, 
                          "nb_docs": stats.get("nb_stock", DefaultStats.NB_STOCK),
                          "embedded_from": []},
            "Warehouse": {"doc_size": warehouse_base(),
                          "fields": WAREHOUSE_FIELDS, 
                          "nb_docs": stats.get("nb_warehouses", DefaultStats.NB_WAREHOUSES),
                          "embedded_from": []},
            "Client":    {"doc_size": client_base(),
                          "fields": CLIENT_FIELDS, 
                          "nb_docs": stats.get("nb_clients", DefaultStats.NB_CLIENTS),
                          "embedded_from": []},
        }

    else:
        raise ValueError(f"Unknown DB config: {db_name}. Choose DB1–DB5.")

    return configs


# Labels for display
DB_LABELS = {
    "DB1": "Prod{[Cat],Supp}, St, Wa, OL, Cl",
    "DB2": "Prod{[Cat],Supp,[St]}, Wa, OL, Cl",
    "DB3": "St{Prod{[Cat],Supp}}, Wa, OL, Cl",
    "DB4": "St, Wa, OL{Prod{[Cat],Supp}}, Cl",
    "DB5": "Prod{[Cat],Supp,[OL]}, St, Wa, Cl",
}
