import os

from config.env import env

# The hosts that a project may connect a language model at. An empty list allows every host.
LANGUAGE_MODEL_HOSTS = env.list("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", default=[])
# Who gives models to every project, by the name in Pydantic AI: https://pydantic.dev/docs/ai/models/overview/
ASSISTANT_PROVIDER = env.str("ASSISTANT_PROVIDER", default="")
# The arguments of the provider there, such as `api_key` and `base_url`.
ASSISTANT_OPTIONS = env.dict("ASSISTANT_OPTIONS", default={})
# The models to choose from. A chat starts with the first one. Only for Anthropic there is a list without this.
CLAUDE = ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]
ASSISTANT_MODELS = [model.strip() for model in env.list("ASSISTANT_MODELS", default=[])] or (
    CLAUDE if ASSISTANT_PROVIDER == "anthropic" else []
)
# Whether rows and single values may be sent to them, or only names and types.
ASSISTANT_SEES_ROWS = env.bool("ASSISTANT_SEES_ROWS", default=False)
# Answers that one process of the API writes at the same time. Each one holds a thread while the model writes.
ASSISTANT_ANSWERS = env.int("DATENSTRECKE_ASSISTANT_ANSWERS", default=6)

# Pydantic AI would print an advertisement and ask PyPI for its newest version.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
