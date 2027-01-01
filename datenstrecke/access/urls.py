from django.urls import path

from datenstrecke.access.apis.audit import AuditExportApi, AuditListApi, InstanceAuditListApi
from datenstrecke.access.apis.gates import GateMlflowApi, GateTemporalApi
from datenstrecke.access.apis.instance_members import (
    InstanceMemberCreateApi,
    InstanceMemberDeleteApi,
    InstanceMemberInviteApi,
    InstanceMemberListApi,
)
from datenstrecke.access.apis.members import (
    ColleagueListApi,
    MemberCreateApi,
    MemberDeleteApi,
    MemberInviteApi,
    MemberListApi,
)
from datenstrecke.access.apis.roles import RoleCreateApi, RoleDeleteApi, RoleListApi, RoleUpdateApi
from datenstrecke.access.apis.scopes import PrincipalScopeListApi, ScopeListApi

urlpatterns = [
    path("roles", RoleListApi.as_view(), name="role-list"),
    path("roles/create", RoleCreateApi.as_view(), name="role-create"),
    path("roles/<uuid:role>/update", RoleUpdateApi.as_view(), name="role-update"),
    path("roles/<uuid:role>/delete", RoleDeleteApi.as_view(), name="role-delete"),
    path("instance/members", InstanceMemberListApi.as_view(), name="instance-member-list"),
    path("instance/members/create", InstanceMemberCreateApi.as_view(), name="instance-member-create"),
    path("instance/members/<uuid:binding>/delete", InstanceMemberDeleteApi.as_view(), name="instance-member-delete"),
    path("instance/members/<uuid:binding>/invite", InstanceMemberInviteApi.as_view(), name="instance-member-invite"),
    path("instance/audit", InstanceAuditListApi.as_view(), name="instance-audit-list"),
    path("projects/<slug:project>/scopes", ScopeListApi.as_view(), name="scope-list"),
    path("projects/<slug:project>/members", MemberListApi.as_view(), name="member-list"),
    path("projects/<slug:project>/people", ColleagueListApi.as_view(), name="colleague-list"),
    path("projects/<slug:project>/members/create", MemberCreateApi.as_view(), name="member-create"),
    path("projects/<slug:project>/members/<uuid:binding>/invite", MemberInviteApi.as_view(), name="member-invite"),
    path("projects/<slug:project>/members/<uuid:binding>/delete", MemberDeleteApi.as_view(), name="member-delete"),
    path(
        "projects/<slug:project>/principals/<uuid:principal>/scopes",
        PrincipalScopeListApi.as_view(),
        name="principal-scope-list",
    ),
    path("projects/<slug:project>/audit", AuditListApi.as_view(), name="audit-list"),
    path("projects/<slug:project>/audit/export", AuditExportApi.as_view(), name="audit-export"),
    path("gates/mlflow", GateMlflowApi.as_view(), name="gate-mlflow"),
    path("gates/temporal", GateTemporalApi.as_view(), name="gate-temporal"),
]
