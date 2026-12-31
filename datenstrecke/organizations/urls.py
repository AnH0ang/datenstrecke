from django.urls import path

from datenstrecke.organizations.apis import members, organizations

ONE = "organizations/<slug:organization>"

urlpatterns = [
    path("organizations", organizations.OrganizationListApi.as_view(), name="organization-list"),
    path("organizations/create", organizations.OrganizationCreateApi.as_view(), name="organization-create"),
    path(ONE, organizations.OrganizationGetApi.as_view(), name="organization-get"),
    path(f"{ONE}/update", organizations.OrganizationUpdateApi.as_view(), name="organization-update"),
    path(f"{ONE}/limits", organizations.OrganizationLimitsSetApi.as_view(), name="organization-limits-set"),
    path(f"{ONE}/delete", organizations.OrganizationDeleteApi.as_view(), name="organization-delete"),
    path(f"{ONE}/usage", organizations.OrganizationUsageGetApi.as_view(), name="organization-usage-get"),
    path(f"{ONE}/members", members.OrganizationMemberListApi.as_view(), name="organization-member-list"),
    path(f"{ONE}/members/create", members.OrganizationMemberCreateApi.as_view(), name="organization-member-create"),
    path(
        f"{ONE}/members/<uuid:binding>/invite",
        members.OrganizationMemberInviteApi.as_view(),
        name="organization-member-invite",
    ),
    path(
        f"{ONE}/members/<uuid:binding>/delete",
        members.OrganizationMemberDeleteApi.as_view(),
        name="organization-member-delete",
    ),
    path("projects/<slug:project>/move", organizations.ProjectMoveApi.as_view(), name="project-move"),
]
