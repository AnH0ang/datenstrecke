from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

studio = never_cache(ensure_csrf_cookie(TemplateView.as_view(template_name="frontend/studio.html")))
