from django.urls import path

from datenstrecke.access import apis

urlpatterns = [
    path("roles", apis.RoleListApi.as_view()),
    path("roles/create", apis.RoleCreateApi.as_view()),
    path("roles/<uuid:role>/update", apis.RoleUpdateApi.as_view()),
    path("roles/<uuid:role>/delete", apis.RoleDeleteApi.as_view()),
    path("instance/members", apis.InstanceMemberListApi.as_view()),
    path("instance/members/create", apis.InstanceMemberCreateApi.as_view()),
    path("instance/members/<uuid:binding>/delete", apis.InstanceMemberDeleteApi.as_view()),
    path("instance/audit", apis.InstanceAuditListApi.as_view()),
    path("projects/<slug:project>/scopes", apis.ScopeListApi.as_view()),
    path("projects/<slug:project>/members", apis.MemberListApi.as_view()),
    path("projects/<slug:project>/members/create", apis.MemberCreateApi.as_view()),
    path("projects/<slug:project>/members/<uuid:binding>/delete", apis.MemberDeleteApi.as_view()),
    path("projects/<slug:project>/principals/<uuid:principal>/scopes", apis.PrincipalScopeListApi.as_view()),
    path("projects/<slug:project>/audit", apis.AuditListApi.as_view()),
    path("projects/<slug:project>/audit/export", apis.AuditExportApi.as_view()),
    path("gates/mlflow", apis.GateMlflowApi.as_view()),
    path("gates/temporal", apis.GateTemporalApi.as_view()),
]
