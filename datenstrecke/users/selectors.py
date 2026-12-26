from django.db.models import QuerySet

from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def user_list() -> QuerySet[User]:
    return User.objects.filter(kind=User.Kind.PERSON, is_active=True).order_by("email")


def service_account_list(*, project: Project) -> QuerySet[User]:
    return User.objects.filter(kind=User.Kind.SERVICE, project=project, is_active=True).order_by("first_name")
