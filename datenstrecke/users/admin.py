from typing import override

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.http import HttpRequest

from datenstrecke.users.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):  # pyrefly: ignore[implicit-any-type-argument]
    """Accounts are made by `user_create`: at sign-up, at the first sign-in or when somebody is added to a project."""

    @override
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False
