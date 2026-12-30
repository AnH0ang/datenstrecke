from typing import Any

from django.conf import settings
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView


class StudioView(TemplateView):
    template_name = "frontend/studio.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        # The built files are the same for every installation, so the page tells the Studio where its errors go.
        sentry = {
            "dsn": settings.SENTRY_STUDIO_DSN,
            "environment": settings.SENTRY_ENVIRONMENT,
            "release": settings.SENTRY_RELEASE,
        }
        return super().get_context_data(**kwargs, sentry=sentry if settings.SENTRY_STUDIO_DSN else None)


studio = never_cache(ensure_csrf_cookie(StudioView.as_view()))
