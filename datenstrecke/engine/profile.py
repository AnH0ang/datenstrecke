"""What the columns of a preview hold: their statistics, and the steps that fit them."""

from pydantic import BaseModel

from datenstrecke.engine.payload import PreviewRequest
from datenstrecke.engine.preview import preview_plan
from datenstrecke.engine.statistics import ColumnStats, statistics
from datenstrecke.engine.suggestions import Suggestion, suggestions
from datenstrecke.engine.workspace import Workspace


class ColumnProfile(ColumnStats):
    suggestions: list[Suggestion]


class Profile(BaseModel):
    rows: int
    """How many rows were looked at."""
    columns: list[ColumnProfile]


def profile_read(workspace: Workspace, request: PreviewRequest) -> Profile:
    """The columns of every row that a preview can reach, not only of the rows that it shows."""
    plan, _ = preview_plan(workspace, request)
    frame = plan.head(request.limit).collect()
    columns = [
        ColumnProfile(**stats.model_dump(), suggestions=suggestions(frame[stats.name], stats))
        for stats in statistics(frame.lazy(), frame.height)
    ]
    return Profile(rows=frame.height, columns=columns)
