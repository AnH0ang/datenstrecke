import io
from typing import Any, Literal

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.sheets import sheet_read
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.workspace import Workspace

MOST = 100_000


class ScoreFile(BaseQuestion):
    """What does the model say about the rows of this file?

    The file and the answer pass through the store, because they are too large for a message. Whoever asks deletes both.
    """

    type: Literal["score_file"] = "score_file"
    file: str
    """Where the file is in the store."""
    ending: Literal["csv", "xlsx", "parquet"]
    into: str
    """Where the answer goes, as Parquet."""
    threshold: float | None = None

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        content = workspace.store.read(self.file)
        if content is None:
            raise StepError("The file is not there any more. Upload it again")
        model = model_open(workspace, self.node, self.fingerprint)
        rows = sheet_read(content, self.ending, model)
        if rows.height > MOST:
            raise StepError(f"The file has {rows.height:,} rows, and {MOST:,} is the most. Use a predict transform")
        scored, written = model.predict(rows, self.threshold), io.BytesIO()
        scored.write_parquet(written)
        workspace.store.write(self.into, written.getvalue())
        return {"rows": scored.height, "added": list(model.added())}
