from django.urls import path

from datenstrecke.runs.apis.approvals import ApprovalDecideApi
from datenstrecke.runs.apis.checks import CheckListApi, CheckProposalListApi
from datenstrecke.runs.apis.inbox import InboxListApi
from datenstrecke.runs.apis.logs import LogListApi
from datenstrecke.runs.apis.node_details import NodeGetApi
from datenstrecke.runs.apis.nodes import NodeExportApi, NodeListApi
from datenstrecke.runs.apis.pools import PoolDeleteApi, PoolListApi, PoolSetApi
from datenstrecke.runs.apis.publishing import BranchPublishApi, ContractGetApi
from datenstrecke.runs.apis.run_actions import RunAssignApi, RunCancelApi, RunCreateApi, RunSettleApi
from datenstrecke.runs.apis.runs import RunGetApi, RunListApi, RunOwnListApi
from datenstrecke.runs.apis.snapshots import SnapshotGetApi
from datenstrecke.runs.apis.system import SystemGetApi
from datenstrecke.runs.apis.trigger_webhooks import (
    TriggerWebhookCallApi,
    TriggerWebhookCreateApi,
    TriggerWebhookDeleteApi,
)
from datenstrecke.runs.apis.triggers import TriggerListApi, TriggerPauseApi, TriggerRunApi

urlpatterns = [
    path("inbox", InboxListApi.as_view(), name="inbox-list"),
    path("runs/own", RunOwnListApi.as_view(), name="run-own-list"),
    path("pools", PoolListApi.as_view(), name="pool-list"),
    path("pools/set", PoolSetApi.as_view(), name="pool-set"),
    path("pools/<uuid:pool>/delete", PoolDeleteApi.as_view(), name="pool-delete"),
    path("instance/system", SystemGetApi.as_view(), name="system-get"),
    path("projects/<slug:project>/build", RunCreateApi.as_view(), name="run-create"),
    path("projects/<slug:project>/merges", BranchPublishApi.as_view(), name="branch-publish"),
    path("projects/<slug:project>/changes/contract", ContractGetApi.as_view(), name="contract-get"),
    path("projects/<slug:project>/runs", RunListApi.as_view(), name="run-list"),
    path("projects/<slug:project>/runs/<uuid:run>", RunGetApi.as_view(), name="run-get"),
    path("projects/<slug:project>/runs/<uuid:run>/logs", LogListApi.as_view(), name="log-list"),
    path("projects/<slug:project>/runs/<uuid:run>/cancel", RunCancelApi.as_view(), name="run-cancel"),
    path("projects/<slug:project>/runs/<uuid:run>/assign", RunAssignApi.as_view(), name="run-assign"),
    path("projects/<slug:project>/runs/<uuid:run>/settle", RunSettleApi.as_view(), name="run-settle"),
    path(
        "projects/<slug:project>/runs/<uuid:run>/approvals/<slug:node>",
        ApprovalDecideApi.as_view(),
        name="approval-decide",
    ),
    path("projects/<slug:project>/nodes", NodeListApi.as_view(), name="node-list"),
    path(
        "projects/<slug:project>/nodes/<slug:node>/snapshots/<slug:fingerprint>",
        SnapshotGetApi.as_view(),
        name="snapshot-get",
    ),
    path("projects/<slug:project>/nodes/<slug:node>", NodeGetApi.as_view(), name="node-get"),
    path("projects/<slug:project>/nodes/<slug:node>/data", NodeExportApi.as_view(), name="node-export"),
    path(
        "projects/<slug:project>/nodes/<slug:node>/checks/proposed",
        CheckProposalListApi.as_view(),
        name="check-proposal-list",
    ),
    path("projects/<slug:project>/checks", CheckListApi.as_view(), name="check-list"),
    path("projects/<slug:project>/triggers", TriggerListApi.as_view(), name="trigger-list"),
    path("projects/<slug:project>/triggers/<slug:name>/pause", TriggerPauseApi.as_view(), name="trigger-pause"),
    path("projects/<slug:project>/triggers/<slug:name>/run", TriggerRunApi.as_view(), name="trigger-run"),
    path(
        "projects/<slug:project>/triggers/<slug:name>/webhook",
        TriggerWebhookCreateApi.as_view(),
        name="trigger-webhook-create",
    ),
    path(
        "projects/<slug:project>/triggers/<slug:name>/webhook/delete",
        TriggerWebhookDeleteApi.as_view(),
        name="trigger-webhook-delete",
    ),
    path("webhooks/<uuid:webhook>/<str:secret>", TriggerWebhookCallApi.as_view(), name="trigger-webhook-call"),
]
