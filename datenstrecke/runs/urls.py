from django.urls import path

from datenstrecke.runs.apis.approvals import ApprovalDecideApi
from datenstrecke.runs.apis.checks import CheckListApi
from datenstrecke.runs.apis.inbox import InboxListApi
from datenstrecke.runs.apis.nodes import NodeExportApi, NodeGetApi, NodeListApi
from datenstrecke.runs.apis.pools import PoolDeleteApi, PoolListApi, PoolSetApi
from datenstrecke.runs.apis.publishing import BranchPublishApi
from datenstrecke.runs.apis.runs import LogListApi, RunCancelApi, RunCreateApi, RunGetApi, RunListApi
from datenstrecke.runs.apis.system import SystemGetApi
from datenstrecke.runs.apis.triggers import TriggerListApi, TriggerPauseApi, TriggerRunApi

urlpatterns = [
    path("inbox", InboxListApi.as_view()),
    path("pools", PoolListApi.as_view()),
    path("pools/set", PoolSetApi.as_view()),
    path("pools/<uuid:pool>/delete", PoolDeleteApi.as_view()),
    path("instance/system", SystemGetApi.as_view()),
    path("projects/<slug:project>/build", RunCreateApi.as_view()),
    path("projects/<slug:project>/merges", BranchPublishApi.as_view()),
    path("projects/<slug:project>/runs", RunListApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>", RunGetApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/logs", LogListApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/cancel", RunCancelApi.as_view()),
    path("projects/<slug:project>/runs/<uuid:run>/approvals/<slug:node>", ApprovalDecideApi.as_view()),
    path("projects/<slug:project>/nodes", NodeListApi.as_view()),
    path("projects/<slug:project>/nodes/<slug:node>", NodeGetApi.as_view()),
    path("projects/<slug:project>/nodes/<slug:node>/data", NodeExportApi.as_view()),
    path("projects/<slug:project>/checks", CheckListApi.as_view()),
    path("projects/<slug:project>/triggers", TriggerListApi.as_view()),
    path("projects/<slug:project>/triggers/<slug:name>/pause", TriggerPauseApi.as_view()),
    path("projects/<slug:project>/triggers/<slug:name>/run", TriggerRunApi.as_view()),
]
