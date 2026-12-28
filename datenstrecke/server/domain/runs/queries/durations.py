from sqlalchemy import func, select, true
from sqlalchemy.dialects.postgresql import array

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session


async def durations_usual(session: Session, project: m.Project, nodes: list[str]) -> dict[str, float]:
    """The duration of the last build of each step, in seconds."""
    if not nodes:
        return {}
    step = func.unnest(array(nodes)).table_valued("node").render_derived(name="step")
    built = (
        select(m.NodeExecution.duration.label("seconds"))
        .join(m.Run, m.Run.id == m.NodeExecution.run_id)
        .where(
            m.NodeExecution.node == step.c.node,
            m.NodeExecution.status == "built",
            m.NodeExecution.duration.is_not(None),
            m.Run.project_id == project.id,
        )
        .order_by(m.NodeExecution.created_at.desc())
        .limit(1)
        .lateral()
    )
    rows = await session.execute(select(step.c.node, built.c.seconds).join(built, true()))
    return {row.node: row.seconds for row in rows}
