"""Rows for tests. Each one is committed, so that the server sees it."""

from itertools import count
from typing import Any

from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session

NUMBERS = count(1)


class Make:
    def __init__(self, session: Session) -> None:
        self.session = session

    async def row(self, row: Any) -> Any:
        self.session.add(row)
        await self.session.commit()
        return row

    async def user(self, **values: Any) -> m.User:
        number = next(NUMBERS)
        given = {"email": f"person{number}@example.com", "first_name": f"Person {number}", "password": "!", **values}
        return await self.row(m.User(**{"username": given["email"], **given}))

    async def group(self, name: str, *members: m.User) -> m.Group:
        group = await self.row(m.Group(name=name))
        for user in members:
            await self.session.execute(m.membership.insert().values(user_id=user.id, group_id=group.id))
        await self.session.commit()
        return group

    async def role(self, name: str) -> m.Role:
        found = await self.session.scalar(select(m.Role).where(m.Role.name == name))
        assert found
        return found

    async def binding(
        self,
        user: m.User | None = None,
        project: m.Project | None = None,
        role: str = "viewer",
        environments: str = "all",
        group: m.Group | None = None,
    ) -> m.RoleBinding:
        given = m.RoleBinding(
            role=await self.role(role), user=user, group=group, project=project, environments=environments
        )
        return await self.row(given)

    async def member(self, project: m.Project, role: str, environments: str = "all") -> m.User:
        """Somebody with one role in a project."""
        user = await self.user()
        await self.binding(user, project, role, environments)
        return user

    async def project(self, **values: Any) -> m.Project:
        """Only the row. A project with a repository is the fixture `shop`."""
        return await self.row(m.Project(**{"slug": f"project{next(NUMBERS)}", **values}))

    async def run(self, project: m.Project | None = None, **values: Any) -> m.Run:
        given = {"environment": "work", "commit": "c" * 40, "run_date": now().date(), **values}
        given.setdefault("created_by", None)
        given["created_by"] = given["created_by"] or await self.user()
        return await self.row(m.Run(project=project or await self.project(), **given))

    async def step(self, run: m.Run | None = None, **values: Any) -> m.NodeExecution:
        number = next(NUMBERS)
        given = {"node": f"step{number}", "type": "query", "position": number, "action": "build", "fingerprint": "f1"}
        given |= values
        return await self.row(
            m.NodeExecution(run=run or await self.run(), **{"outputs": [f"{given['node']}_out"], **given})
        )

    async def snapshot(self, project: m.Project | None = None, **values: Any) -> m.Snapshot:
        manifest = {"metrics": {}, "model": None, "output": None}
        given = {
            "node": "totals",
            "fingerprint": f"f{next(NUMBERS)}",
            "kind": "table",
            "environment": "work",
            "built_at": now(),
            "manifest": manifest,
            **values,
        }
        given["summary"] = m.summary_of(given["manifest"])
        return await self.row(m.Snapshot(project_id=(project or await self.project()).id, **given))

    async def pointer(self, snapshot: m.Snapshot, environment: str = "work") -> m.Pointer:
        return await self.row(
            m.Pointer(
                project_id=snapshot.project_id,
                environment=environment,
                node=snapshot.node,
                fingerprint=snapshot.fingerprint,
                snapshot_id=snapshot.id,
            )
        )

    async def check(self, run: m.Run | None = None, **values: Any) -> m.CheckResult:
        run, number = run or await self.run(), next(NUMBERS)
        given = {
            "node": "totals",
            "fingerprint": "f1",
            "key": f"key{number}",
            "index": number,
            "type": "unique",
            "label": "unique: kind",
            "severity": "error",
            "status": "passed",
            **values,
        }
        return await self.row(
            m.CheckResult(project_id=run.project_id, environment=run.environment, run_id=run.id, **given)
        )

    async def approval(self, run: m.Run | None = None, **values: Any) -> m.Approval:
        given = {"node": f"dataset{next(NUMBERS)}", "fingerprint": "f1", **values}
        return await self.row(m.Approval(run_id=(run or await self.run()).id, **given))

    async def model(self, project: m.Project | None = None, **values: Any) -> m.Snapshot:
        """A snapshot of a trained model."""
        return await self.snapshot(
            project, **{"node": "churn_model", "kind": "model", "manifest": model_manifest(), **values}
        )

    async def evaluation(self, model: m.Snapshot, **values: Any) -> m.Snapshot:
        """What was measured about the version of a snapshot."""
        given = {
            "node": "evaluation",
            "kind": "evaluation",
            "fingerprint": f"f{next(NUMBERS)}",
            "environment": "work",
            "built_at": now(),
            "manifest": evaluation_manifest(model),
            **values,
        }
        given["summary"] = m.summary_of(given["manifest"])
        return await self.row(m.Snapshot(project_id=model.project_id, **given))

    async def notebook(
        self, project: m.Project | None = None, owner: m.User | None = None, **values: Any
    ) -> m.NotebookSession:
        given = {"environment": "work", "path": "notebooks/explore.py", **values}
        return await self.row(
            m.NotebookSession(project=project or await self.project(), owner=owner or await self.user(), **given)
        )


def model_manifest() -> dict[str, Any]:
    return {
        "metrics": {"f1": 0.7, "auc": 0.9},
        "model": {
            "version": "3",
            "metric": "auc",
            "task": "classification",
            "target": "churned",
            "features": ["age", "plan"],
            "schema_": {"age": "Int64", "plan": "String"},
            "classes": [False, True],
            "params": {"depth": 3},
            "trained_on": "train@f0",
            "run_id": "r1",
            "lock": "abc",
        },
        "output": None,
        "report": {"importance": [["age", 0.6]], "warnings": [{"code": "few_rows", "message": "Only 80 rows"}]},
    }


def evaluation_manifest(model: m.Snapshot) -> dict[str, Any]:
    group = {"value": "a|b", "rows": 30, "metrics": {"f1": 0.5, "roc_auc": 0.7}}
    return {
        "parts": {"inputs": {model.node: model.fingerprint, "test": "t0"}},
        "metrics": {"profit": 4.5, "roc_auc": 0.8},
        "model": None,
        "report": {
            "metric": "roc_auc",
            "losses": [{"feature": "age", "loss": 0.21, "spread": 0.01}],
            "groups": [{"column": "country", "groups": [group]}],
            "fairness": [{"column": "sex", "outcome": "True", "measures": {"demographic_parity": 0.75}}],
            "warnings": [],
        },
    }
