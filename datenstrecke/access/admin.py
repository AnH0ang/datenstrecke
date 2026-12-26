from django.contrib import admin
from django.http import HttpRequest

from datenstrecke.access.models import AuditEntry, Role, RoleBinding


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "preset", "description")


@admin.register(RoleBinding)
class RoleBindingAdmin(admin.ModelAdmin):
    list_display = ("role", "user", "group", "project", "environments")
    list_filter = ("role", "project")


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    """The log is append-only, also for staff."""

    list_display = ("created_at", "principal", "operation", "project", "environment", "target", "outcome")
    list_filter = ("outcome", "project")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
