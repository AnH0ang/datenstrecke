"""What is worth a second look after a training or an evaluation."""

import polars as pl

from datenstrecke.learning.answers import Answers
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.model import Model
from datenstrecke.learning.warnings import Subject, warnings_find
from tests.learning.samples import CUSTOMERS, LOGISTIC, fitted, leaves, value


def examined(model: Model, rows: pl.DataFrame, metric: str, **values: object) -> dict[str, str]:
    answers = Answers.of(model, rows)
    subject = Subject(answers, rows, metric, metrics_measure(answers), **values)  # type: ignore[arg-type]
    return {found.code: found.message for found in warnings_find(subject)}


def test_warnings_after_training() -> None:
    found = examined(leaves(), CUSTOMERS.head(50), "roc_auc", learned=CUSTOMERS, before={"roc_auc": 1.0})
    assert set(found) == {"few_rows", "leakage"}
    assert "Only 50 rows" in found["few_rows"]
    keyed = CUSTOMERS.with_row_index("id").with_columns(id=pl.col("id").cast(pl.Int64), one=pl.lit(1.0))
    guess = fitted(LOGISTIC, "leaves", ["id", "one", "noise"], keyed)
    found = examined(guess, keyed, "f1", learned=keyed, before={"f1": 0.9})
    assert {"overfitting", "unused_features", "no_skill"} <= set(found)
    assert found["unused_features"] == (
        "one has one value only; id looks like a row number or a key. Leave such columns out"
    )


def test_warnings_after_an_evaluation() -> None:
    assert "seen_rows" in examined(leaves(), CUSTOMERS, "roc_auc")
    others = CUSTOMERS.with_columns(pl.col("noise") + 0.5)
    assert "seen_rows" not in examined(leaves(), others, "roc_auc")
    assert "shifted" in examined(value(), others.with_columns(pl.col("value").shuffle(1)), "r2", before={"r2": 0.9})
    rare = CUSTOMERS.with_columns(leaves=pl.int_range(pl.len()) < 10)
    assert "Only 2.5% of the rows are True" in examined(leaves(), rare, "roc_auc")["imbalance"]
