use laravel::db::Json;
use laravel::model::{BelongsTo, model};
use laravel::str::Uuid;
use laravel::time::Timestamp;

use crate::models::Project;

/// A schedule from the manifest on `main`. What it builds is read from there when it fires.
#[model]
pub struct Trigger {
    pub id: Uuid,
    pub project_id: Uuid,
    pub name: String,
    pub cron: String,
    pub timezone: String,
    #[default]
    pub paused: bool,
    pub next_run_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub project: BelongsTo<Project>,
}

/// A named group of workers that transforms can be routed to. Its workers read the queue of the same name.
#[model]
pub struct Pool {
    pub id: Uuid,
    pub name: String,
    #[default]
    pub description: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}

impl Pool {
    pub const DEFAULT: &str = "default";
    pub const BUILT_IN: [(&str, &str); 1] = [(Self::DEFAULT, "Builds")];

    pub fn is_built_in(&self) -> bool {
        Self::BUILT_IN.iter().any(|(name, _)| *name == self.name)
    }
}

/// A process that said a moment ago which pools it serves.
#[model]
pub struct Worker {
    pub id: String,
    pub pools: Json<Vec<String>>,
    pub seen_at: Timestamp,
}
