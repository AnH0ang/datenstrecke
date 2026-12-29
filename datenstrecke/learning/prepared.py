"""What is known about the columns that reach the estimator of a pipeline."""

from typing import Any


def columns_prepared(pipeline: Any, features: list[str]) -> list[str]:
    """Their names. Empty when a step does not say what it makes of the features, or calls two of them alike."""
    if not hasattr(pipeline, "steps") or len(pipeline) == 1:
        return features
    try:
        # A number that stands for a category has a decimal point, which nobody wants to read.
        names = map(str, pipeline[:-1].get_feature_names_out())
        return [name if name in features else name.removesuffix(".0") for name in names]
    except (AttributeError, ValueError):
        return []


def categories_prepared(pipeline: Any) -> dict[str, dict[int, str]]:
    """For each column with whole numbers in the place of categories: what the numbers stand for."""
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import OrdinalEncoder

    found = {}
    for step in getattr(pipeline, "named_steps", {}).values():
        for _, made, columns in step.transformers_ if isinstance(step, ColumnTransformer) else ():
            last: Any = made[-1] if hasattr(made, "steps") else made
            if not isinstance(last, OrdinalEncoder):
                continue
            kept = last.get_params()["encoded_missing_value"]
            for name, values in zip(columns, last.categories_, strict=True):
                said = {place: str(value).removesuffix(".0") for place, value in enumerate(values)}
                # A missing number can be without a place of its own, and then goes wherever the tree sends it.
                found[name] = {place: value for place, value in said.items() if value != "nan"}
                found[name] |= {place: "empty" for place, value in said.items() if value == "None"}
                if "nan" in said.values() and kept == kept:
                    found[name][kept] = "empty"
    return found
