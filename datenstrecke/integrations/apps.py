from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "datenstrecke.integrations"

    def ready(self) -> None:
        from datenstrecke.integrations import checks  # noqa: F401
