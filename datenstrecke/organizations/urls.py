from django.urls import path

from datenstrecke.organizations.apis.limits import OrganizationLimitsSetApi
from datenstrecke.organizations.apis.members import (
    OrganizationMemberCreateApi,
    OrganizationMemberDeleteApi,
    OrganizationMemberInviteApi,
    OrganizationMemberListApi,
)
from datenstrecke.organizations.apis.organizations import (
    OrganizationCreateApi,
    OrganizationDeleteApi,
    OrganizationGetApi,
    OrganizationListApi,
    OrganizationUpdateApi,
)
from datenstrecke.organizations.apis.project_moves import ProjectMoveApi
from datenstrecke.organizations.apis.usage import OrganizationUsageGetApi

ONE = "organizations/<slug:organization>"

urlpatterns = [
    path("organizations", OrganizationListApi.as_view(), name="organization-list"),
    path("organizations/create", OrganizationCreateApi.as_view(), name="organization-create"),
    path(ONE, OrganizationGetApi.as_view(), name="organization-get"),
    path(f"{ONE}/update", OrganizationUpdateApi.as_view(), name="organization-update"),
    path(f"{ONE}/limits", OrganizationLimitsSetApi.as_view(), name="organization-limits-set"),
    path(f"{ONE}/delete", OrganizationDeleteApi.as_view(), name="organization-delete"),
    path(f"{ONE}/usage", OrganizationUsageGetApi.as_view(), name="organization-usage-get"),
    path(f"{ONE}/members", OrganizationMemberListApi.as_view(), name="organization-member-list"),
    path(f"{ONE}/members/create", OrganizationMemberCreateApi.as_view(), name="organization-member-create"),
    path(
        f"{ONE}/members/<uuid:binding>/invite",
        OrganizationMemberInviteApi.as_view(),
        name="organization-member-invite",
    ),
    path(
        f"{ONE}/members/<uuid:binding>/delete",
        OrganizationMemberDeleteApi.as_view(),
        name="organization-member-delete",
    ),
    path("projects/<slug:project>/move", ProjectMoveApi.as_view(), name="project-move"),
]
