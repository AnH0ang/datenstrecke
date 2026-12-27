from django.contrib import admin

from datenstrecke.common.admin import BaseReadOnlyAdmin
from datenstrecke.registry.models import ModelCard, ModelNote


@admin.register(ModelNote)
class ModelNoteAdmin(BaseReadOnlyAdmin):
    list_display = ("snapshot", "tags", "edited_by", "updated_at")


@admin.register(ModelCard)
class ModelCardAdmin(BaseReadOnlyAdmin):
    list_display = ("node", "project", "contact", "edited_by", "updated_at")
    list_filter = ("project",)
