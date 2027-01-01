from datenstrecke.runs.workflows.builds import BuildWorkflow
from datenstrecke.runs.workflows.lateness import LatenessWorkflow
from datenstrecke.runs.workflows.remotes import RemoteCheckWorkflow, RemotesWorkflow, RemoteSyncWorkflow
from datenstrecke.runs.workflows.retention import RetentionWorkflow
from datenstrecke.runs.workflows.triggers import TriggerWorkflow, WatchWorkflow

WORKFLOWS = [
    BuildWorkflow,
    TriggerWorkflow,
    WatchWorkflow,
    LatenessWorkflow,
    RetentionWorkflow,
    RemotesWorkflow,
    RemoteSyncWorkflow,
    RemoteCheckWorkflow,
]
