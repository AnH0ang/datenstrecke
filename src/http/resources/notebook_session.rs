use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::{NotebookSession, SessionStatus};

#[derive(Clone, Debug, Serialize)]
pub struct NotebookSessionResource {
    pub id: Uuid,
    pub path: String,
    pub environment: String,
    pub status: SessionStatus,
    pub owner: String,
    pub owner_id: Uuid,
    pub error: String,
    pub commit: String,
    pub created_at: Timestamp,
    pub ended_at: Option<Timestamp>,
    /// Where the browser finds the editor.
    pub url: String,
}

/// `owner` has to be loaded.
impl From<&NotebookSession> for NotebookSessionResource {
    fn from(session: &NotebookSession) -> Self {
        Self {
            id: session.id,
            path: session.path.clone(),
            environment: session.environment.clone(),
            status: session.status,
            owner: session.owner.label().to_owned(),
            owner_id: session.owner_id,
            error: session.error.clone(),
            commit: session.commit.clone(),
            created_at: session.created_at,
            ended_at: session.ended_at,
            url: session.url(),
        }
    }
}
