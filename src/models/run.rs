use laravel::db::Json;
use laravel::model::{BelongsTo, Faker, HasMany, HasOne, IntoCreate, create, factory, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::{Timestamp, civil::Date};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::models::{CheckResult, Project, User, UserKind};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum RunStatus {
    Queued,
    Running,
    Succeeded,
    Failed,
    Cancelled,
}

impl RunStatus {
    /// As it is written in an address.
    pub fn parse(name: &str) -> Option<Self> {
        serde_json::from_value(name.into()).ok()
    }

    pub const ACTIVE: [Self; 2] = [Self::Queued, Self::Running];

    pub fn is_active(self) -> bool {
        Self::ACTIVE.contains(&self)
    }
}

/// One execution of a build plan.
#[model]
pub struct Run {
    pub id: Uuid,
    pub project_id: Uuid,
    pub environment: String,
    pub commit: String,
    /// Datasets, transforms or flows. Empty means every step that is not run only on request.
    pub targets: Json<Vec<String>>,
    pub params: Json<Map<String, Value>>,
    pub run_date: Date,
    #[default]
    pub force: bool,
    pub status: RunStatus,
    #[default]
    pub error: String,
    /// The trigger that started it, or nothing for a person.
    #[default]
    pub trigger: String,
    pub created_by_id: Uuid,
    /// When somebody asked to stop it. The steps that are running notice it themselves.
    pub cancelled_at: Option<Timestamp>,
    pub started_at: Option<Timestamp>,
    pub finished_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub project: BelongsTo<Project>,
    #[belongs_to]
    pub created_by: BelongsTo<User>,
    #[has_one]
    pub plan: HasOne<Option<RunPlan>>,
    #[has_many]
    pub steps: HasMany<RunStep>,
    #[has_many]
    pub check_results: HasMany<CheckResult>,
    #[has_many]
    pub approvals: HasMany<Approval>,
}

impl Run {
    pub fn duration(&self) -> Option<f64> {
        seconds_between(self.started_at, self.finished_at)
    }
}

#[factory(Run)]
pub struct RunFactory;

impl RunFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<Run> {
        let _ = fake;

        create!(Run {
            environment: "prod",
            commit: "0000000000000000000000000000000000000000",
            targets: Vec::<String>::new(),
            params: Map::new(),
            run_date: laravel::now().date(),
            status: RunStatus::Succeeded,
            project: Project::factory(),
            created_by: User::factory(),
        })
    }
}

/// The plan of a run as the engine made it. It is large, and only the workers read it.
#[model]
pub struct RunPlan {
    #[key]
    pub run_id: Uuid,
    pub plan: Value,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum StepStatus {
    Queued,
    Running,
    /// For a person to decide.
    Waiting,
    Built,
    Reused,
    Kept,
    Inlined,
    Failed,
    Skipped,
}

impl StepStatus {
    /// Nothing was computed.
    pub const IDLE: [Self; 4] = [Self::Kept, Self::Inlined, Self::Skipped, Self::Reused];
    /// Not at an end yet.
    pub const OPEN: [Self; 3] = [Self::Queued, Self::Running, Self::Waiting];

    pub fn is_good(self) -> bool {
        matches!(self, Self::Built | Self::Reused | Self::Kept | Self::Inlined)
    }

    pub fn is_open(self) -> bool {
        Self::OPEN.contains(&self)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    Build,
    Reuse,
    Inline,
    Keep,
}

/// One step in one run: a transform with the datasets it writes, or a dataset that is read.
#[model]
pub struct RunStep {
    pub id: Uuid,
    pub run_id: Uuid,
    /// Copied from the run, so that the newest execution of a step is found through one index.
    pub project_id: Uuid,
    pub environment: String,
    pub node: String,
    #[column("type")]
    #[serde(rename = "type")]
    pub kind: String,
    pub outputs: Json<Vec<String>>,
    /// The outputs that keep a snapshot.
    pub stored: Json<Vec<String>>,
    pub needs: Json<Vec<String>>,
    pub position: i32,
    pub action: Action,
    #[default]
    pub reason: String,
    #[default]
    pub fingerprint: String,
    pub pool: String,
    pub retries: i32,
    pub timeout_seconds: i64,
    pub status: StepStatus,
    #[default]
    pub attempts: i32,
    pub rows: Option<i64>,
    pub peak_memory: Option<i64>,
    #[default]
    pub error: String,
    /// When a worker was asked to run it. A step without this waits for the ones that it reads from.
    pub dispatched_at: Option<Timestamp>,
    pub started_at: Option<Timestamp>,
    pub finished_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub run: BelongsTo<Run>,
}

impl RunStep {
    pub fn duration(&self) -> Option<f64> {
        seconds_between(self.started_at, self.finished_at)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum ApprovalStatus {
    Waiting,
    Approved,
    Rejected,
    Expired,
}

/// A new snapshot of a dataset that waits for a person.
#[model]
pub struct Approval {
    pub id: Uuid,
    pub run_id: Uuid,
    pub node: String,
    pub fingerprint: String,
    pub status: ApprovalStatus,
    #[default]
    pub comment: String,
    pub decided_by_id: Option<Uuid>,
    pub decided_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub run: BelongsTo<Run>,
    #[belongs_to]
    pub decided_by: BelongsTo<Option<User>>,
}

#[expect(
    clippy::cast_precision_loss,
    reason = "a duration in milliseconds is far below the limit of a float"
)]
fn seconds_between(start: Option<Timestamp>, end: Option<Timestamp>) -> Option<f64> {
    Some(end?.duration_since(start?).as_millis() as f64 / 1000.0)
}

impl User {
    /// Whether a run that it started came from a trigger.
    pub fn is_service_account(&self) -> bool {
        self.kind == UserKind::Service
    }
}
