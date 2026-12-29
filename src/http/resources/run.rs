use std::collections::HashMap;

use laravel::str::Uuid;
use laravel::time::{Timestamp, civil::Date};
use serde::Serialize;
use serde_json::{Map, Value};

use super::CheckResource;
use crate::models::{Action, Approval, ApprovalStatus, Run, RunStatus, RunStep, StepStatus};

#[derive(Clone, Debug, Serialize)]
pub struct RunResource {
    pub id: Uuid,
    pub environment: String,
    pub commit: String,
    pub targets: Vec<String>,
    pub params: Map<String, Value>,
    pub run_date: Date,
    pub force: bool,
    pub status: RunStatus,
    pub error: String,
    pub trigger: String,
    pub starter: String,
    pub created_at: Timestamp,
    pub started_at: Option<Timestamp>,
    pub finished_at: Option<Timestamp>,
    pub duration: Option<f64>,
}

/// `created_by` has to be loaded.
impl From<&Run> for RunResource {
    fn from(run: &Run) -> Self {
        Self {
            id: run.id,
            environment: run.environment.clone(),
            commit: run.commit.clone(),
            targets: run.targets.to_vec(),
            params: run.params.0.clone(),
            run_date: run.run_date,
            force: run.force,
            status: run.status,
            error: run.error.clone(),
            trigger: run.trigger.clone(),
            starter: run.created_by.label().to_owned(),
            created_at: run.created_at,
            started_at: run.started_at,
            finished_at: run.finished_at,
            duration: run.duration(),
        }
    }
}

/// A run in a list, with how many of its steps are done.
#[derive(Clone, Debug, Serialize)]
pub struct RunRow {
    #[serde(flatten)]
    pub run: RunResource,
    pub node_count: u64,
    pub node_done: u64,
}

/// A run with its steps, checks and approvals, which have to be loaded.
#[derive(Clone, Debug, Serialize)]
pub struct RunDetail {
    #[serde(flatten)]
    pub run: RunResource,
    pub nodes: Vec<StepResource>,
    pub checks: Vec<CheckResource>,
    pub approvals: Vec<ApprovalResource>,
    /// The seconds that the last build of each step took.
    pub usual_durations: HashMap<String, f64>,
}

impl RunDetail {
    pub fn new(run: &Run, usual_durations: HashMap<String, f64>) -> Self {
        Self {
            run: run.into(),
            nodes: run.steps.iter().map(Into::into).collect(),
            checks: run.check_results.iter().cloned().map(Into::into).collect(),
            approvals: run.approvals.iter().map(Into::into).collect(),
            usual_durations,
        }
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct StepResource {
    pub node: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub outputs: Vec<String>,
    pub action: Action,
    pub reason: String,
    pub fingerprint: String,
    pub needs: Vec<String>,
    pub status: StepStatus,
    pub attempts: i32,
    pub rows: Option<i64>,
    pub peak_memory: Option<i64>,
    pub error: String,
    pub started_at: Option<Timestamp>,
    pub finished_at: Option<Timestamp>,
    pub duration: Option<f64>,
}

impl From<&RunStep> for StepResource {
    fn from(step: &RunStep) -> Self {
        Self {
            node: step.node.clone(),
            kind: step.kind.clone(),
            outputs: step.outputs.to_vec(),
            action: step.action,
            reason: step.reason.clone(),
            fingerprint: step.fingerprint.clone(),
            needs: step.needs.to_vec(),
            status: step.status,
            attempts: step.attempts,
            rows: step.rows,
            peak_memory: step.peak_memory,
            error: step.error.clone(),
            started_at: step.started_at,
            finished_at: step.finished_at,
            duration: step.duration(),
        }
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct ApprovalResource {
    pub node: String,
    pub status: ApprovalStatus,
    pub comment: String,
    pub decided_by: String,
    pub decided_at: Option<Timestamp>,
    pub created_at: Timestamp,
}

/// `decided_by` has to be loaded.
impl From<&Approval> for ApprovalResource {
    fn from(approval: &Approval) -> Self {
        Self {
            node: approval.node.clone(),
            status: approval.status,
            comment: approval.comment.clone(),
            decided_by: approval
                .decided_by
                .as_ref()
                .map(|user| user.label().to_owned())
                .unwrap_or_default(),
            decided_at: approval.decided_at,
            created_at: approval.created_at,
        }
    }
}
