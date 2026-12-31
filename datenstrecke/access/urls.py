from django.urls import path

from datenstrecke.access import apis

urlpatterns = [
    path("roles", apis.RoleListApi.as_view(), name="role-list"),
    path("roles/create", apis.RoleCreateApi.as_view(), name="role-create"),
    path("roles/<uuid:role>/update", apis.RoleUpdateApi.as_view(), name="role-update"),
    path("roles/<uuid:role>/delete", apis.RoleDeleteApi.as_view(), name="role-delete"),
    path("instance/members", apis.InstanceMemberListApi.as_view(), name="instance-member-list"),
    path("instance/members/create", apis.InstanceMemberCreateApi.as_view(), name="instance-member-create"),
    path(
        "instance/members/<uuid:binding>/delete", apis.InstanceMemberDeleteApi.as_view(), name="instance-member-delete"
    ),
    path(
        "instance/members/<uuid:binding>/invite", apis.InstanceMemberInviteApi.as_view(), name="instance-member-invite"
    ),
    path("instance/audit", apis.InstanceAuditListApi.as_view(), name="instance-audit-list"),
    path("projects/<slug:project>/scopes", apis.ScopeListApi.as_view(), name="scope-list"),
    path("projects/<slug:project>/members", apis.MemberListApi.as_view(), name="member-list"),
    path("projects/<slug:project>/people", apis.ColleagueListApi.as_view(), name="colleague-list"),
    path("projects/<slug:project>/members/create", apis.MemberCreateApi.as_view(), name="member-create"),
    path("projects/<slug:project>/members/<uuid:binding>/invite", apis.MemberInviteApi.as_view(), name="member-invite"),
    path("projects/<slug:project>/members/<uuid:binding>/delete", apis.MemberDeleteApi.as_view(), name="member-delete"),
    path(
        "projects/<slug:project>/principals/<uuid:principal>/scopes",
        apis.PrincipalScopeListApi.as_view(),
        name="principal-scope-list",
    ),
    path("projects/<slug:project>/audit", apis.AuditListApi.as_view(), name="audit-list"),
    path("projects/<slug:project>/audit/export", apis.AuditExportApi.as_view(), name="audit-export"),
    path("gates/mlflow", apis.GateMlflowApi.as_view(), name="gate-mlflow"),
    path("gates/temporal", apis.GateTemporalApi.as_view(), name="gate-temporal"),
]
