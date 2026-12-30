import os

from config.env import env

# The hosts that a project may connect a language model at. An empty list allows every host.
LANGUAGE_MODEL_HOSTS = env.list("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", default=[])
# Answers that one process of the API writes at the same time. Each one holds a thread while the model writes.
ASSISTANT_ANSWERS = env.int("DATENSTRECKE_ASSISTANT_ANSWERS", default=6)
# The language model of `just dev --ollama`, which every project gets. Empty everywhere else.
OLLAMA_MODEL = env.str("DATENSTRECKE_OLLAMA_MODEL", default="")
OLLAMA_URL = env.str("DATENSTRECKE_OLLAMA_URL", default="")

# Pydantic AI would print an advertisement and ask PyPI for its newest version.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
