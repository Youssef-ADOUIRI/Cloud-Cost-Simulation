# ============================================================
# config.py — Infrastructure Constants & Default Statistics
# ============================================================

class Constants:
    """Infrastructure parameters for cost calculations."""

    # ── Network ──
    BANDWIDTH       = 1.00e+08   # B/s  (100 MB/s)
    NET_PRICE_EURO  = 0.011e-09  # €/B  (= 0.011 / 10^9)
    NET_CO2_KG      = 1.1e-11    # kgCO2eq / B

    # ── RAM ──
    RAM_SPEED       = 2.50e+10   # B/s  (25 GB/s)
    RAM_CO2_KG      = 2.8e-11    # kgCO2eq / B

    # ── Sizes ──
    INDEX_SIZE      = 1_000_000  # 10^6 B per index
    POINTER_SIZE    = 8          # B per pointer
    QUERY_MSG_SIZE  = 150        # B per query message
    KEY_OVERHEAD    = 12         # B per JSON key overhead


class DefaultStats:
    """
    Default business statistics — editable for scenario evaluation.
    These values are used when not overridden in settings.json.
    """
    NB_CLIENTS      = 10_000_000          # 10^7
    NB_PRODUCTS     = 100_000             # 10^5
    NB_ORDER_LINES  = 4_000_000_000       # 4 × 10^9
    NB_WAREHOUSES   = 200
    NB_SERVERS      = 1_000

    # Stock: every product × every warehouse, even if qty=0
    NB_STOCK        = NB_PRODUCTS * NB_WAREHOUSES  # 2 × 10^7
    NB_STOCK_PER_PRODUCT = NB_WAREHOUSES           # 200 stock entries per product

    # Business assumptions
    ORDERS_PER_CLIENT       = 100
    PRODUCTS_PER_CLIENT     = 20
    AVG_CATEGORIES          = 2        # 1–5, avg 2
    NB_BRANDS               = 5_000
    NB_APPLE_PRODUCTS       = 50
    NB_DATES                = 365      # order lines evenly over 1 year