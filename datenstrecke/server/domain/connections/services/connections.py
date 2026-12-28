import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from datenstrecke.engine.connections import BaseConnection
from datenstrecke.engine.payload import secret_name
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

BUILT_IN = "project"


def name_check(name: str) -> str:
    """Names that the files of a project use."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", name):
        raise ApplicationError("Use lower-case letters, digits, - and _", attr="name")
    return name


class ConnectionService(BaseService[m.Connection], model=m.Connection):
    """Names that flow files use. Where they lead depends on the environment."""

    async def of_project(self, project: m.Project) -> list[m.Connection]:
        found = select(m.Connection).where(m.Connection.project_id == project.id).order_by(m.Connection.name)
        return list(await self.session.scalars(found.options(selectinload(m.Connection.bindings))))

    async def find(self, project: m.Project, name: str) -> m.Connection:
        return await self.get_one(project_id=project.id, name=name, load=[selectinload(m.Connection.bindings)])

    async def users(self, project: m.Project) -> dict[str, list[str]]:
        """Connection to the datasets on `main` that live in it."""
        found: dict[str, list[str]] = {}
        for name, dataset in (await definition_get(project, m.MAIN)).datasets.items():
            if dataset.connection:
                found.setdefault(dataset.connection, []).append(name)
        return found

    async def define(
        self, project: m.Project, *, name: str, description: str, bindings: Mapping[str, Mapping[str, Any] | None]
    ) -> m.Connection:
        """Create or change a connection. A secret that is left out keeps its value."""
        if name == BUILT_IN:
            raise ApplicationError("`project` is built in. Upload files to it instead", code="reserved_name")
        known = {connection.name: connection for connection in await self.of_project(project)}
        if any(secret_name(name, "") == secret_name(other, "") for other in known if other != name):
            raise ApplicationError(f"{name} is too close to the name of another connection", code="reserved_name")
        connection = known.get(name) or m.Connection(project_id=project.id, name=name_check(name), bindings=[])
        connection.description = description
        for kind, values in bindings.items():
            binding = next((item for item in connection.bindings if item.kind == kind), None)
            if values is not None:
                binding_fill(project, connection, kind, dict(values), binding)
            elif binding:
                connection.bindings.remove(binding)
        return await self.save(connection)

    async def remove(self, connection: m.Connection) -> None:
        await self.session.delete(connection)
        await self.session.flush()

    async def resolve(self, project: m.Project, environment: str) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
        """Bindings of one environment without secrets, and the secrets as environment variables."""
        kind = "prod" if environment == m.PROD else "dev"
        found: dict[str, dict[str, Any]] = {BUILT_IN: {"type": "local", "root": str(project.data_folder / "uploads")}}
        secrets: dict[str, str] = {}
        for connection in await self.of_project(project):
            binding = next((item for item in connection.bindings if item.kind == kind), None)
            if binding:
                found[connection.name] = {"type": binding.type, **binding.config}
                secrets |= {secret_name(connection.name, field): value for field, value in binding.secrets.items()}
        return found, secrets


def binding_fill(
    project: m.Project, connection: m.Connection, kind: str, values: dict[str, Any], binding: m.Binding | None
) -> None:
    """Say where a connection leads in an environment."""
    type_name = values.pop("type", "")
    if type_name not in BaseConnection.registry:
        raise ApplicationError(f"Unknown connection type {type_name}", code="unknown_type")
    if type_name == "local":
        values["root"] = local_root_resolve(project, str(values.get("root", "")))
    kept = dict(binding.secrets) if binding and binding.type == type_name else {}
    given = {field: values.pop(field) for field in BaseConnection.registry[type_name].secrets if field in values}
    secrets = {**kept, **{field: value for field, value in given.items() if value}}
    try:
        BaseConnection.parse({"type": type_name, **values, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        field = str(first["loc"][-1]) if first["loc"] else "type"
        raise ApplicationError(f"{field}: {first['msg']}", code="invalid_connection") from error
    if binding is None:
        binding = m.Binding(kind=kind)
        connection.bindings.append(binding)
    binding.type, binding.config, binding.secrets = type_name, values, secrets
    binding.tested_at, binding.test_error = None, ""


def local_root_resolve(project: m.Project, given: str) -> str:
    """A `local` connection stays inside the data folder of its project, or it could read every other one."""
    base = project.data_folder.resolve()
    root = (base / given.strip("/")).resolve() if not given.startswith(str(base)) else Path(given).resolve()
    if not root.is_relative_to(base):
        raise ApplicationError("The folder must stay inside the data folder of the project", code="invalid_path")
    root.mkdir(parents=True, exist_ok=True)
    return str(root)
