import os

from config.env import env

# The hosts that a project may connect a language model at. An empty list allows every host.
LANGUAGE_MODEL_HOSTS = env.list("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", default=[])
# The models that the installation provides to every project, and that a chat starts with in this order. Anthropic is on
# as soon as there is a key, and an API like the one of OpenAI as soon as there are models, because not all need a key.
ANTHROPIC_API_KEY = env.str("DATENSTRECKE_ANTHROPIC_API_KEY", default="")
ANTHROPIC_MODELS = env.list("DATENSTRECKE_ANTHROPIC_MODELS", default=[]) or [
    "claude-opus-5-6",
    "claude-sonnet-5-6",
    "claude-haiku-5-5",
]
OPENAI_API_KEY = env.str("DATENSTRECKE_OPENAI_API_KEY", default="")
OPENAI_BASE_URL = env.str("DATENSTRECKE_OPENAI_BASE_URL", default="") or "https://api.openai.com/v1"
OPENAI_MODELS = env.list("DATENSTRECKE_OPENAI_MODELS", default=[])
PROVIDED_MODELS = [
    *(
        {"type": "anthropic", "model": model.strip(), "base_url": "", "api_key": ANTHROPIC_API_KEY}
        for model in ANTHROPIC_MODELS
        if ANTHROPIC_API_KEY
    ),
    *(
        {"type": "openai", "model": model.strip(), "base_url": OPENAI_BASE_URL, "api_key": OPENAI_API_KEY}
        for model in OPENAI_MODELS
    ),
]
# Whether rows and single values may be sent to them, or only names and types.
PROVIDED_MODELS_SEE_ROWS = env.bool("DATENSTRECKE_PROVIDED_MODELS_SEE_ROWS", default=False)
# Answers that one process of the API writes at the same time. Each one holds a thread while the model writes.
ASSISTANT_ANSWERS = env.int("DATENSTRECKE_ASSISTANT_ANSWERS", default=6)

# Pydantic AI would print an advertisement and ask PyPI for its newest version.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
