import asyncio
from collections.abc import Mapping
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.assistant.providers import BaseProvider
from datenstrecke.server.domain.assistant.schemas import LanguageModelInput, LanguageModelTest
from datenstrecke.server.domain.connections.services.connections import name_check
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)

WORD = "datenstrecke"
PATIENCE = 90
"""Seconds for a test. A server that has to load the model first takes a while."""


def provider_get(type: str, config: Mapping[str, Any], secrets: Mapping[str, Any]) -> BaseProvider:
    """What talks to a language model, or an error that names the field that is wrong."""
    if type not in BaseProvider.registry:
        raise ApplicationError(f"Unknown type {type}", code="unknown_type")
    try:
        return BaseProvider.parse({"type": type, **config, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        # An error of the whole definition, such as an address that is not allowed, names no field.
        field = next((f"{part}: " for part in first["loc"][1:]), "")
        raise ApplicationError(field + first["msg"].removeprefix("Value error, "), code="invalid_model") from error


class LanguageModelService(BaseService[m.LanguageModel], model=m.LanguageModel):
    """The models that a project connects itself."""

    async def of_project(self, project: m.Project) -> list[m.LanguageModel]:
        found = select(m.LanguageModel).where(m.LanguageModel.project_id == project.id)
        return list(await self.session.scalars(found.order_by(m.LanguageModel.name)))

    async def define(self, project: m.Project, name: str, data: LanguageModelInput) -> m.LanguageModel:
        """Connect a language model, or change one. A secret that is left out keeps its value."""
        found = await self.get_one_or_none(project_id=project.id, name=name) or m.LanguageModel(
            project_id=project.id, name=name_check(name), type="", config={}, secrets={}
        )
        # A key goes to nobody but the server that it was given for.
        same = (found.type, found.config.get("base_url", "")) == (data.type, data.base_url)
        given = {"api_key": data.api_key, "headers": data.headers}
        kept = {**(found.secrets if same else {}), **{field: value for field, value in given.items() if value}}
        config = {"model": data.model, "base_url": data.base_url}
        provider_get(data.type, config, kept)
        found.type, found.config, found.secrets, found.sees_rows = data.type, config, kept, data.sees_rows
        found.tested_at, found.test_error = None, ""
        return await self.save(found)

    async def remove(self, language_model: m.LanguageModel) -> None:
        await self.session.delete(language_model)
        await self.session.flush()

    async def test(self, language_model: m.LanguageModel) -> LanguageModelTest:
        """Ask the model to use a tool, as the assistant does, and remember how it went."""
        provider = provider_get(language_model.type, language_model.config, language_model.secrets)
        # The model can take its time, and nobody needs the database meanwhile.
        await self.session.commit()
        error = await tool_try(provider)
        language_model.tested_at, language_model.test_error = now(), error[:500]
        await self.save(language_model)
        logger.info("language model tested", name=language_model.name, ok=not error)
        return LanguageModelTest(ok=not error, error=error)


async def tool_try(provider: BaseProvider) -> str:
    """What is wrong with a model, or nothing."""
    from pydantic_ai import Agent
    from pydantic_ai.exceptions import AgentRunError

    from datenstrecke.server.domain.assistant.problems import problem_of

    said: list[str] = []

    def word_say(word: str) -> str:
        """Say a word."""
        said.append(word)
        return "Done"

    agent = Agent(tools=[word_say], instructions="You test a connection. Do what you are asked with the tools.")
    try:
        # As a stream, because the assistant needs one.
        async with (
            asyncio.timeout(PATIENCE),
            provider.connect() as model,
            agent.run_stream(f"Say the word {WORD} with word_say.", model=model) as answer,
        ):
            await answer.get_output()
    except TimeoutError:
        return f"No answer within {PATIENCE} seconds"
    except AgentRunError as error:
        return problem_of(error)
    if WORD not in said:
        return "The model answers, but it does not use tools. The assistant needs a model that does"
    return ""
