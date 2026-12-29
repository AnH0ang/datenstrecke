use indexmap::IndexMap;
use laravel::db::Json;
use laravel::model::{BelongsTo, HasOne, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::models::ModelNote;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum SnapshotKind {
    Table,
    Model,
    Evaluation,
}

/// One immutable build of a dataset. The rows are in the store, and this is what lists need to know about them.
#[model]
pub struct Snapshot {
    pub id: Uuid,
    pub project_id: Uuid,
    pub node: String,
    pub fingerprint: String,
    pub kind: SnapshotKind,
    pub rows: Option<i64>,
    pub size: i64,
    pub duration: f64,
    #[default]
    pub commit: String,
    /// Where it was built first.
    pub environment: String,
    pub run_id: Option<Uuid>,
    /// The names of its columns, in their order.
    pub columns: Json<Vec<String>>,
    /// The main one first.
    pub metrics: Json<IndexMap<String, f64>>,
    /// Of an evaluation: the metrics of which less is better, if that was recorded.
    pub minimized: Option<Json<Vec<String>>>,
    /// The snapshots that it was made from: dataset to fingerprint.
    pub inputs: Json<IndexMap<String, String>>,
    /// Of a model.
    #[default]
    pub version: String,
    pub built_at: Timestamp,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[has_one]
    pub manifest: HasOne<SnapshotManifest>,
    #[has_one]
    pub note: HasOne<Option<ModelNote>>,
}

/// Everything that the engine recorded about a snapshot: statistics, reports, what a model is made of. It is large.
#[model]
pub struct SnapshotManifest {
    #[key]
    pub snapshot_id: Uuid,
    pub manifest: Value,
}

/// The current snapshot of a dataset in one environment.
#[model]
pub struct Pointer {
    pub id: Uuid,
    pub project_id: Uuid,
    pub environment: String,
    pub node: String,
    pub fingerprint: String,
    pub snapshot_id: Uuid,
    pub moved_by_id: Option<Uuid>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub snapshot: BelongsTo<Snapshot>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum Severity {
    Error,
    Warn,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum CheckStatus {
    Passed,
    Failed,
    Waiting,
}

/// The result of one check on one snapshot of a dataset in one run.
#[model]
pub struct CheckResult {
    #[serde(skip)]
    pub id: Uuid,
    #[serde(skip)]
    pub project_id: Uuid,
    #[serde(skip)]
    pub environment: String,
    pub node: String,
    pub fingerprint: String,
    #[serde(rename = "run")]
    pub run_id: Option<Uuid>,
    #[serde(skip)]
    pub key: String,
    #[column("index")]
    #[serde(rename = "index")]
    pub place: i32,
    #[column("type")]
    #[serde(rename = "type")]
    pub kind: String,
    pub label: String,
    pub severity: Severity,
    pub status: CheckStatus,
    #[default]
    pub detail: String,
    pub value: Option<f64>,
    pub created_at: Timestamp,
}

impl CheckResult {
    /// Whether the pointer stays where it is because of this result.
    pub fn blocks(&self) -> bool {
        self.status == CheckStatus::Failed && self.severity == Severity::Error
    }
}
