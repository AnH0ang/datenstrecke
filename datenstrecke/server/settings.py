"""What an operator can set, from the environment or from a `.env` file in the working directory."""

from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, BeforeValidator, Field, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
"""The folder that holds the package. A lockfile of a project finds datenstrecke here."""
STATE = Path(".datenstrecke")

Names = Annotated[
    list[str],
    NoDecode,
    BeforeValidator(lambda given: [part for part in given.split(",") if part] if isinstance(given, str) else given),
]
"""Several values, separated by commas."""


class BaseGroup(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", populate_by_name=True)


class ServerSettings(BaseGroup):
    model_config = SettingsConfigDict(env_prefix="DATENSTRECKE_")

    # The names from before the server left Django still work, so that an update needs no change of a `.env` file.
    debug: bool = Field(False, validation_alias=AliasChoices("DATENSTRECKE_DEBUG", "DJANGO_DEBUG"))
    secret_key: str = Field("", validation_alias=AliasChoices("DATENSTRECKE_SECRET_KEY", "DJANGO_SECRET_KEY"))
    encryption_keys: Names = ["datenstrecke"]
    """Encrypts the secrets of connections, together with the secret key. The first one writes, all of them read."""
    host: str = ""
    """The public host name. Empty, or with a colon at its start, stands for every name."""
    secure_cookies: bool = True
    store: str = str(STATE / "store")
    """Snapshots, logs and previews, as an fsspec URL. Only workers write here."""
    repos: Path = STATE / "repos"
    """Bare repositories, and one read-only checkout per commit."""
    data: Path = STATE / "data"
    """The only place that `local` connections and uploads may point to."""
    environments: Path = STATE / "envs"
    """Project environments, by the hash of their lockfile."""
    password_sign_in: bool = False
    """For development and for an installation without an identity provider."""
    admin_email: str = ""
    """The first person with instance:admin. Applied by `setup` and at sign-in."""
    admin_password: str = ""
    language_model_hosts: Names = []
    """The hosts that a project may connect a language model at. An empty list allows every host."""
    worker_threads: int = 4
    """Activities that one worker runs at the same time."""
    ready_engines: int = 2
    """Processes that a worker of the interactive pool keeps loaded, so that a check or a preview need not wait."""
    worker_host: str = ""
    """The name that other containers know a worker by. Its host name when empty."""

    @model_validator(mode="before")
    @classmethod
    def development(cls, values: dict[str, Any]) -> dict[str, Any]:
        """Development runs without a secret, and over plain HTTP."""
        debug = values.get("debug") or values.get("DATENSTRECKE_DEBUG") or values.get("DJANGO_DEBUG")
        if str(debug).lower() in ("1", "on", "true", "yes"):
            values.setdefault("secure_cookies", False)
            if not any(values.get(name) for name in ("secret_key", "DATENSTRECKE_SECRET_KEY", "DJANGO_SECRET_KEY")):
                values["secret_key"] = "only-for-development"
        return values

    @model_validator(mode="after")
    def complete(self) -> "ServerSettings":
        if not self.secret_key:
            raise ValueError("Set DATENSTRECKE_SECRET_KEY")
        # A process of a project runs in another folder.
        self.repos, self.data, self.environments = (
            path.absolute() for path in (self.repos, self.data, self.environments)
        )
        if "://" not in self.store:
            self.store = str(Path(self.store).absolute())
        return self

    @property
    def hosts(self) -> list[str]:
        """The host names that the server answers to. Empty stands for every name."""
        return [self.host, "localhost"] if self.host and not self.host.startswith(":") else []


class DatabaseSettings(BaseGroup):
    model_config = SettingsConfigDict(env_prefix="DATABASE_")

    url: str = "postgres://postgres:postgres@localhost:5432/datenstrecke"
    pool_size: int = 16


class ProviderSettings(BaseGroup):
    """The keys of a place to sign in. It is on as soon as it has a client ID."""

    client_id: str = ""
    client_secret: str = ""


class GoogleSettings(ProviderSettings):
    model_config = SettingsConfigDict(env_prefix="GOOGLE_")


class GitlabSettings(ProviderSettings):
    model_config = SettingsConfigDict(env_prefix="GITLAB_")


class GithubSettings(ProviderSettings):
    model_config = SettingsConfigDict(env_prefix="GITHUB_")


class OidcSettings(ProviderSettings):
    """The provider of the company. Only its groups count, and only its addresses can be vouched for."""

    model_config = SettingsConfigDict(env_prefix="OIDC_")

    server_url: str = ""
    name: str = "Single sign-on"
    group_claim: str = "groups"
    email_verified: bool = False
    """For a provider that never sends `email_verified`, such as Microsoft Entra ID."""


class TemporalSettings(BaseGroup):
    model_config = SettingsConfigDict(env_prefix="TEMPORAL_")

    address: str = "localhost:7233"


class MlflowSettings(BaseGroup):
    model_config = SettingsConfigDict(env_prefix="MLFLOW_")

    tracking_uri: str = "http://localhost:5000"


class MailSettings(BaseGroup):
    """The mail server for notifications. Without a host there is none."""

    model_config = SettingsConfigDict(env_prefix="SMTP_")

    host: str = ""
    port: int = 587
    security: Literal["starttls", "tls", "none"] = "starttls"
    user: str = ""
    password: str = ""
    sender: str = Field("", validation_alias="SMTP_FROM")


class Settings:
    """All groups, each read on its own."""

    def __init__(self) -> None:
        self.server = ServerSettings()
        self.database = DatabaseSettings()
        self.oidc = OidcSettings()
        self.google = GoogleSettings()
        self.gitlab = GitlabSettings()
        self.github = GithubSettings()
        self.temporal = TemporalSettings()
        self.mlflow = MlflowSettings()
        self.mail = MailSettings()
        self.mail.sender = self.mail.sender or f"datenstrecke@{self.server.host or 'localhost'}"


@cache
def settings_get() -> Settings:
    return Settings()
