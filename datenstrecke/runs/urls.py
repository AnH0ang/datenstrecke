from django.urls import path

from datenstrecke.runs import apis

urlpatterns = [
    path("inbox", apis.InboxListApi.as_view()),
    path("pools", apis.PoolListApi.as_view()),
    path("pools/set", apis.PoolSetApi.as_view()),
    path("pools/<uuid:pool>/delete", apis.PoolDeleteApi.as_view()),
    path("instance/system", apis.SystemGetApi.as_view()),
    path("projects/<slug:project>/build", apis.RunCreateApi.as_view()),
    path("projects/<slug:project>/merges", apis.BranchPublishApi.as_view()),
    path("projects/<slug:project>/runs", apis.RunListApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>", apis.RunGetApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/logs", apis.LogListApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/cancel", apis.RunCancelApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/approvals/<slug:node>", apis.ApprovalDecideApi.as_view()),
    path("projects/<slug:project>/nodes", apis.NodeListApi.as_view()),
    path("projects/<slug:project>/nodes/<slug:node>", apis.NodeGetApi.as_view()),
    path("projects/<slug:project>/nodes/<slug:node>/data", apis.NodeExportApi.as_view()),
    path("projects/<slug:project>/checks", apis.CheckListApi.as_view()),
    path("projects/<slug:project>/triggers", apis.TriggerListApi.as_view()),
    path("projects/<slug:project>/triggers/<slug:name>/pause", apis.TriggerPauseApi.as_view()),
    path("projects/<slug:project>/triggers/<slug:name>/run", apis.TriggerRunApi.as_view()),
]
