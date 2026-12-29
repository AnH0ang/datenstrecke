use std::path::PathBuf;

use laravel::crypt::Encrypted;
use laravel::model::{BelongsTo, Faker, HasMany, IntoCreate, create, factory, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};

use crate::config::Paths;
use crate::models::{Channel, Connection, Conversation, LanguageModel, NotebookSession, Run, Trigger, User};

/// A git repository. The unit of collaboration and access.
#[model(route_key = "slug")]
pub struct Project {
    pub id: Uuid,
    pub slug: String,
    /// Copied from the manifest on `main`, so that a list of projects reads no repository.
    #[default]
    pub description: String,
    #[default]
    pub remote_url: String,
    #[serde(skip)]
    pub remote_token: Option<Encrypted<String>>,
    pub remote_synced_at: Option<Timestamp>,
    #[default]
    pub remote_error: String,
    #[default]
    pub keep_snapshots: i64,
    #[default]
    pub keep_days: i64,
    /// How often old snapshots were deleted. See [`crate::services::engine::Shelf`].
    #[default]
    #[serde(skip)]
    pub cleanups: i64,
    #[serde(skip)]
    pub created_by_id: Option<Uuid>,
    pub created_at: Timestamp,
    #[serde(skip)]
    pub updated_at: Timestamp,

    #[has_many]
    pub channels: HasMany<Channel>,
    #[has_many]
    pub connections: HasMany<Connection>,
    #[has_many]
    pub conversations: HasMany<Conversation>,
    #[has_many]
    pub language_models: HasMany<LanguageModel>,
    #[has_many]
    pub notebook_sessions: HasMany<NotebookSession>,
    #[has_many]
    pub runs: HasMany<Run>,
    #[has_many]
    pub triggers: HasMany<Trigger>,
}

impl Project {
    /// The folder of the project on the server's own volume: uploads and `local` connections.
    pub fn data_folder(&self) -> PathBuf {
        laravel::config().section::<Paths>().data.join(&self.slug)
    }
}

#[factory(Project)]
pub struct ProjectFactory;

impl ProjectFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<Project> {
        create!(Project {
            slug: format!("project-{}", fake.unique().number(1..=999_999_i64))
        })
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum MergeRequestStatus {
    Open,
    Merged,
    Closed,
}

/// Title and description of what a branch brings to `main`. One is open per branch.
#[model]
pub struct MergeRequest {
    pub id: Uuid,
    pub project_id: Uuid,
    pub branch: String,
    pub title: String,
    #[default]
    pub description: String,
    pub status: MergeRequestStatus,
    pub author_id: Uuid,
    pub merged_by_id: Option<Uuid>,
    #[default]
    pub merged_commit: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub author: BelongsTo<User>,
}
