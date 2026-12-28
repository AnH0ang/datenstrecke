from django.urls import re_path

from datenstrecke.frontend import views

urlpatterns = [
    # The Studio has a router of its own. What is missing below these paths is an error and not the page, so that a tab
    # from before an update notices that its files are gone.
    re_path(r"^(?!(?:api|accounts|admin|static)(?:/|$))", views.studio, name="studio"),
]
