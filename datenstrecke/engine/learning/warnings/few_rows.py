from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class FewRows(BaseWarning):
    code = "few_rows"

    def find(self, subject: Subject) -> str | None:
        if subject.rows.height >= 100:
            return None
        return (
            f"Only {subject.rows.height} rows measure the model, so its metrics are uncertain. "
            "Hold out more rows, or cross-validate"
        )
