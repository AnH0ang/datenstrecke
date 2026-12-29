use laravel::model::{BelongsTo, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};

use crate::models::{Project, User};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum SessionStatus {
    Starting,
    Running,
    Stopped,
    Failed,
}

impl SessionStatus {
    pub const ACTIVE: [Self; 2] = [Self::Starting, Self::Running];

    pub fn is_active(self) -> bool {
        Self::ACTIVE.contains(&self)
    }
}

/// One marimo edit server. Only its owner reaches it.
#[model]
pub struct NotebookSession {
    pub id: Uuid,
    pub project_id: Uuid,
    pub environment: String,
    pub path: String,
    pub owner_id: Uuid,
    pub status: SessionStatus,
    /// Host and port of the server.
    #[default]
    pub address: String,
    #[default]
    pub error: String,
    #[default]
    pub commit: String,
    pub seen_at: Option<Timestamp>,
    pub stopped_at: Option<Timestamp>,
    pub ended_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub project: BelongsTo<Project>,
    #[belongs_to]
    pub owner: BelongsTo<User>,
}

impl NotebookSession {
    pub fn url(&self) -> String {
        format!("/notebooks/{}/", self.id)
    }

    /// How the token is called that the code in the notebook reads the project with.
    pub fn token_name(&self) -> String {
        format!("notebook {}", self.id)
    }
}
