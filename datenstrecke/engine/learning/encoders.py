"""Encodings that scikit-learn has no class for, put together from its own classes and from public functions.

So a stored model needs nothing of datenstrecke. The notebook of a version shows the source of the encodings that were
used, so each function stands on its own.
"""

from typing import Any

import polars as pl


def sql_encoder(names: list[str], formulas: dict[str, str]) -> Any:
    """A column for each name and formula. In a formula, ? stands for the column. The model keeps them as SQL."""
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import FunctionTransformer

    steps = []
    for label, formula in formulas.items():
        quoted = ['"' + name.replace('"', '""') + '"' for name in names]
        columns = ", ".join(f"CAST({formula.replace('?', name)} AS DOUBLE) AS {name}" for name in quoted)
        query = {"query": f"SELECT {columns} FROM self"}
        steps.append(
            (label, FunctionTransformer(pl.DataFrame.sql, kw_args=query, feature_names_out="one-to-one"), names)
        )
    label: Any = "{feature_name} ({transformer_name})"
    return ColumnTransformer(steps, verbose_feature_names_out=label)


def share_encoder(column: pl.Series) -> Any:
    """Each category becomes the share of the rows that have it. One that was never seen becomes 0."""
    from functools import partial

    import numpy as np
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, OrdinalEncoder

    column = column.fill_nan(None) if column.dtype.is_float() else column
    known = column.drop_nulls().unique().sort().to_list()
    shares = [(column == value).sum() / len(column) for value in known]
    # A missing value is the last but one place, and a category without a place the last one.
    shares += [column.null_count() / len(column), 0.0]
    places = OrdinalEncoder(
        categories=[[*known, float("nan") if column.dtype.is_float() else None]],
        handle_unknown="use_encoded_value",
        unknown_value=-1,
        encoded_missing_value=-2,
        dtype=int,
    )
    return make_pipeline(places, FunctionTransformer(partial(np.take, shares), feature_names_out="one-to-one"))


def word_encoder(name: str, words: int) -> Any:
    """The most frequent words of a text, each as a column. A word counts more when few other rows have it (TF-IDF)."""
    import numpy as np
    from sklearn.compose import ColumnTransformer
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer

    steps = make_pipeline(
        SimpleImputer(missing_values=None, strategy="constant", fill_value="", keep_empty_features=True),
        FunctionTransformer(np.ravel, feature_names_out="one-to-one"),
        TfidfVectorizer(max_features=words),
    )
    label: Any = name.replace("{", "{{").replace("}", "}}") + " ({feature_name})"
    return ColumnTransformer([("words", steps, [name])], sparse_threshold=0, verbose_feature_names_out=label)
