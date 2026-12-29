use indexmap::IndexMap;
use laravel::str::Uuid;
use serde::Serialize;

use super::{CheckResource, SnapshotResource};
use crate::models::{RunStep, StepStatus};
use crate::queries::{NodeState, Role, summary};

/// What an environment holds for a dataset or a transform.
#[derive(Clone, Debug, Serialize)]
pub struct NodeResource {
    pub node: String,
    pub role: Role,
    pub flow: String,
    #[serde(rename = "type")]
    pub kind_of_step: String,
    pub kind: String,
    pub description: String,
    pub transform: String,
    pub outputs: Vec<String>,
    pub connection: String,
    pub snapshot: Option<SnapshotResource>,
    pub check_status: &'static str,
    pub checks: Vec<CheckResource>,
    pub columns: Vec<String>,
    pub metrics: IndexMap<String, f64>,
    pub version: String,
    pub last_status: String,
    pub last_error: String,
    pub last_run: String,
    pub last_duration: Option<f64>,
}

impl From<NodeState> for NodeResource {
    fn from(state: NodeState) -> Self {
        let (snapshot, last) = (state.snapshot.as_ref(), state.last.as_ref());

        Self {
            snapshot: snapshot.map(Into::into),
            columns: snapshot.map(|snapshot| snapshot.columns.to_vec()).unwrap_or_default(),
            metrics: snapshot.map(|snapshot| snapshot.metrics.0.clone()).unwrap_or_default(),
            version: snapshot.map(|snapshot| snapshot.version.clone()).unwrap_or_default(),
            last_status: last.map(|step| word(step.status)).unwrap_or_default(),
            last_error: last.map(|step| step.error.clone()).unwrap_or_default(),
            last_run: last
                .map(|step| step.run_id)
                .as_ref()
                .map(Uuid::to_string)
                .unwrap_or_default(),
            last_duration: last.and_then(RunStep::duration),
            check_status: summary(&state.checks),
            checks: state.checks.into_iter().map(Into::into).collect(),
            node: state.node,
            role: state.role,
            flow: state.flow,
            kind_of_step: state.kind_of_step,
            kind: state.kind,
            description: state.description,
            transform: state.transform,
            outputs: state.outputs,
            connection: state.connection,
        }
    }
}

fn word(status: StepStatus) -> String {
    serde_json::to_value(status)
        .ok()
        .and_then(|value| value.as_str().map(str::to_owned))
        .unwrap_or_default()
}
