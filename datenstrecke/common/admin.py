from typing import override

from django.contrib import admin
from django.http import HttpRequest


class BaseReadOnlyAdmin(admin.ModelAdmin):  # pyrefly: ignore[implicit-any-type-argument]
    """For what only services may write, because they check rules and keep the audit log."""

    @override
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    @override
    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    @override
    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False
