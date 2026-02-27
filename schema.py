# ============================================================
# schema.py — Document & Projection Size Calculations
# ============================================================

from config import Constants
from db_configs import TYPE_SIZES


class Schema:
    """
    Computes document and projection sizes based on the active
    DB configuration (DB1–DB5).
    """

    @staticmethod
    def _resolve_collection(collection_name, db_collections):
        """
        If the collection exists as top-level, return its info dict.
        Otherwise, find the parent that embeds it (via embedded_from).
        Returns (resolved_name, info) or (None, None).
        """
        info = db_collections.get(collection_name)
        if info is not None:
            return collection_name, info
        # Search for a parent that embeds this collection
        for parent_name, parent_info in db_collections.items():
            if collection_name in parent_info.get("embedded_from", []):
                return parent_name, parent_info
        return None, None

    @staticmethod
    def get_doc_size(collection_name, db_collections):
        """
        Returns the full document size (bytes) for a collection
        in the active DB config. Resolves embedded collections
        to their parent.
        """
        _, info = Schema._resolve_collection(collection_name, db_collections)
        if info is None:
            return 0
        return info["doc_size"]

    @staticmethod
    def get_projection_size(collection_name, projection_keys, db_collections):
        """
        Calculates the byte size of a projection (subset of fields).
        Resolves embedded collections to their parent so that
        merged fields are available for lookup.
        """
        _, info = Schema._resolve_collection(collection_name, db_collections)
        if info is None:
            return 0

        fields = info.get("fields", {})
        size = 0
        for key in projection_keys:
            f_type = fields.get(key, "integer")  # default to integer for aliases
            size += TYPE_SIZES.get(f_type, 8) + Constants.KEY_OVERHEAD
        return size

    @staticmethod
    def get_collection_size(collection_name, db_collections):
        """
        Total size of a collection = nb_docs x doc_size.
        Uses nb_docs from the db_collections config.
        """
        info = db_collections.get(collection_name)
        if info is None:
            return 0
        nb_docs = info.get("nb_docs", 0)
        doc_size = info["doc_size"]
        return nb_docs * doc_size

    @staticmethod
    def print_doc_sizes(db_collections):
        """Pretty-print document sizes AND collection sizes for all collections."""
        print(f"\n  {'Collection':<14} {'Doc Size':>12} {'Nb Docs':>16} {'Collection Size':>20}   Embeds")
        print("  " + "-" * 80)
        for name, info in db_collections.items():
            doc_sz = info['doc_size']
            nb_docs = info.get('nb_docs', 0)
            coll_sz = nb_docs * doc_sz
            embedded = info.get("embedded_from", [])
            emb_str = ', '.join(embedded) if embedded else "-"
            print(f"  {name:<14} {doc_sz:>10,} B {nb_docs:>14,} {coll_sz:>18,.0f} B   {emb_str}")
        print("  " + "-" * 80)