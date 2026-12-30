from django.apps import AppConfig
from django.conf import settings


class IntegrationsConfig(AppConfig):
    name = "datenstrecke.integrations"

    def ready(self) -> None:
        from datenstrecke.integrations import checks  # noqa: F401

        if settings.SENTRY_DSN:
            from datenstrecke.integrations.reporting import reporting_start

            reporting_start()
