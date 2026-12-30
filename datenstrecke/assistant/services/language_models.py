import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from datenstrecke.assistant.models import LanguageModel
from datenstrecke.assistant.providers import BaseProvider
from datenstrecke.assistant.selectors import provider_get
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)

OLLAMA = "ollama"
WORD = "datenstrecke"
PATIENCE = 90
"""Seconds for a test. A server that has to load the model first takes a while."""


@transaction.atomic
def language_model_set(
    *, project: Project, name: str, type: str, config: Mapping[str, Any], secrets: Mapping[str, Any], sees_rows: bool
) -> LanguageModel:
    """Connect a language model, or change one. A secret that is left out keeps its value."""
    found = project.language_models.filter(name=name).first() or LanguageModel(project=project, name=name)
    # A key goes to nobody but the server that it was given for.
    same = (found.type, found.config.get("base_url", "")) == (type, config.get("base_url", ""))
    given = {field: value for field, value in secrets.items() if value}
    kept = {**(found.secrets if same else {}), **given}
    provider_get(type=type, config=dict(config), secrets=kept)
    found.type, found.config, found.secrets, found.sees_rows = type, dict(config), kept, sees_rows
    found.tested_at, found.test_error = None, ""
    found.full_clean()
    found.save()
    return found


def ollama_connect(*, project: Project) -> None:
    """Connect the model of `just dev --ollama`, if it runs and the project has none of that name yet."""
    if not settings.OLLAMA_URL or project.language_models.filter(name=OLLAMA).exists():
        return
    language_model_set(
        project=project,
        name=OLLAMA,
        type="openai",
        config={"model": settings.OLLAMA_MODEL, "base_url": settings.OLLAMA_URL},
        secrets={},
        sees_rows=True,  # They stay on the machine.
    )


@transaction.atomic
def language_model_delete(*, language_model: LanguageModel) -> None:
    language_model.delete()


@dataclass(frozen=True)
class LanguageModelTest:
    ok: bool
    error: str


def language_model_test(*, language_model: LanguageModel) -> LanguageModelTest:
    """Ask the model to use a tool, as the assistant does, and remember how it went."""
    provider = provider_get(type=language_model.type, config=language_model.config, secrets=language_model.secrets)
    error = asyncio.run(tool_try(provider))
    language_model.tested_at, language_model.test_error = timezone.now(), error[:500]
    language_model.save(update_fields=["tested_at", "test_error", "updated_at"])
    logger.info("language model tested", project=language_model.project.slug, name=language_model.name, ok=not error)
    return LanguageModelTest(ok=not error, error=error)


async def tool_try(provider: BaseProvider) -> str:
    """What is wrong with a model, or nothing."""
    from pydantic_ai import Agent
    from pydantic_ai.exceptions import AgentRunError

    from datenstrecke.assistant.problems import problem_of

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
