from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class SeenRows(BaseWarning):
    """Rows that the model learned from say nothing about how it does on others."""

    code = "seen_rows"

    def find(self, subject: Subject) -> str | None:
        sample, columns = subject.model.sample, [*subject.model.features, subject.model.target]
        if subject.learned is not None or sample is None or subject.model.target not in sample.columns:
            return None
        # Predictions that were made before the truth was known can't have been learned from it.
        if subject.answers.recorded:
            return None
        rows = subject.rows.select(columns).cast(dict(sample.select(columns).schema.items()), strict=False)
        # Where many rows look alike anyway, finding one again proves nothing.
        if rows.n_unique() < 0.95 * rows.height:
            return None
        seen = sample.select(columns).join(rows.unique(), on=columns, how="semi", nulls_equal=True).height
        share = seen / sample.height
        if share < 0.02:
            return None
        return (
            f"About {share:.0%} of the rows that the model learned from are in this dataset as well, "
            "so its metrics are too good. Split the data first"
        )
