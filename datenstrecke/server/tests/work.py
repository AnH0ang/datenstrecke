"""What tests do to a project: edit its files and build it."""

from typing import Any

from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.schemas import Committed, FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.integrations import repositories

PATH = "flows/main.yaml"
CODE = """
  double:
    type: python
    inputs: {orders: orders}
    outputs: {data: doubled}
    code: |
      import polars as pl

      def double(orders: pl.DataFrame) -> pl.DataFrame:
          return orders.with_columns(pl.col("amount") * 2)
"""
"""A transform that holds its code. It goes behind the last one of `FLOW`."""


def hash_of(branch: str = "work", path: str = PATH) -> str:
    return next(file.hash for file in repositories.file_list("shop", branch) if file.path == path)


async def save(
    project: m.Project, actor: m.User, text: str, *, branch: str = "work", path: str = PATH, base: str | None = "now"
) -> Committed:
    files = [FileWrite(path=path, content=text, base_hash=hash_of(branch, path) if base == "now" else base)]
    return await commit_create(project, branch=branch, message="Edit", files=files, actor=actor)


async def edit(project: m.Project, actor: m.User, old: str, new: str) -> Committed:
    text = repositories.file_read("shop", "work", PATH)[0]
    assert old in text
    return await save(project, actor, text.replace(old, new))


async def build(
    session: Session, project: m.Project, actor: m.User, inline: Any, environment: str = "work", **options: Any
) -> m.Run:
    run = await RunService(session).ask(project, environment, actor=actor, **options)
    await session.commit()
    await inline(run.id)
    await session.refresh(run)
    return run


async def steps_of(session: Session, run: m.Run) -> dict[str, m.NodeExecution]:
    found = await session.scalars(
        select(m.NodeExecution)
        .where(m.NodeExecution.run_id == run.id)
        .order_by(m.NodeExecution.position)
        .execution_options(populate_existing=True)
    )
    return {step.node: step for step in found}


async def statuses(session: Session, run: m.Run) -> dict[str, str]:
    return {name: step.status for name, step in (await steps_of(session, run)).items()}
