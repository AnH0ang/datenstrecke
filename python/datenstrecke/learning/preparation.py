from typing import Any


def preparation_build(numeric: list[str], text: list[str], *, scaled: bool, rare: float) -> Any:
    """Turns feature columns into numbers. Gaps become the median, and every frequent text gets a column."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    numbers = SimpleImputer(strategy="median", keep_empty_features=True)
    encoder = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=rare, sparse_output=False)
    return ColumnTransformer(
        [
            ("numeric", make_pipeline(numbers, StandardScaler()) if scaled else numbers, numeric),
            ("text", encoder, text),
        ],
        verbose_feature_names_out=False,
    )
