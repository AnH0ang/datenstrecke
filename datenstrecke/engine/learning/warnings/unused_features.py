import polars as pl

from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class UnusedFeatures(BaseWarning):
    code = "unused_features"

    def find(self, subject: Subject) -> str | None:
        if subject.learned is None:
            return None
        rows = subject.learned.select(subject.model.features)
        same = [name for name in rows.columns if rows[name].drop_nulls().n_unique() < 2]
        empty = [name for name in rows.columns if name not in same and rows[name].null_count() > rows.height / 2]
        keys = [
            name
            for name, dtype in rows.schema.items()
            if dtype.is_integer() and rows.height > 50 and rows.select(pl.col(name).n_unique()).item() == rows.height
        ]
        parts = [
            f"{', '.join(same)} {'has' if len(same) == 1 else 'have'} one value only" if same else "",
            f"{', '.join(empty)} {'is' if len(empty) == 1 else 'are'} empty in most rows" if empty else "",
            f"{', '.join(keys)} {'looks' if len(keys) == 1 else 'look'} like a row number or a key" if keys else "",
        ]
        found = "; ".join(filter(None, parts))
        return f"{found}. Leave such columns out" if found else None
