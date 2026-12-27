from django.contrib import admin

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.common.admin import BaseReadOnlyAdmin


@admin.register(Role)
class RoleAdmin(BaseReadOnlyAdmin):
    list_display = ("name", "preset", "description")


@admin.register(RoleBinding)
class RoleBindingAdmin(BaseReadOnlyAdmin):
    list_display = ("role", "user", "group", "project", "environments")
    list_filter = ("role", "project")


@admin.register(AuditEntry)
class AuditEntryAdmin(BaseReadOnlyAdmin):
    """The log is append-only, also for staff."""

    list_display = ("created_at", "principal", "operation", "project", "environment", "target", "outcome")
    list_filter = ("outcome", "project")
