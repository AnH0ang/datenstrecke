"""What the columns of a preview hold: their statistics, and the steps that fit them."""

from pydantic import BaseModel

from datenstrecke.flows.preview import preview_plan
from datenstrecke.flows.suggestions import Suggestion, suggestions
from datenstrecke.runs.payload import PreviewRequest
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.statistics import ColumnStats, statistics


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
