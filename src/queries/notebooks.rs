use std::path::Path;

use laravel::str::Uuid;

use crate::access::branch_of;
use crate::models::{NotebookSession, Project, SessionStatus, User};
use crate::services::blocking;
use crate::services::git::{File, Repository};

impl Project {
    /// The notebooks on the branch of an environment.
    pub async fn notebooks(&self, environment: &str) -> laravel::Result<Vec<File>> {
        let (slug, branch) = (self.slug.clone(), branch_of(environment).to_owned());
        let mut files = blocking(move || Repository::open(&slug)?.files(&branch)).await?;
        files.retain(|file| is_notebook(&file.path));

        Ok(files)
    }

    /// The sessions that are open in an environment, with their owners.
    pub async fn open_sessions(&self, environment: &str) -> laravel::Result<Vec<NotebookSession>> {
        let sessions = self
            .notebook_sessions()
            .filter(NotebookSession::environment.eq(environment))
            .filter(NotebookSession::status.is_in(SessionStatus::ACTIVE))
            .with(NotebookSession::owner)
            .order_by(NotebookSession::id)
            .get()
            .await?;

        Ok(sessions.into_iter().collect())
    }
}

impl NotebookSession {
    /// The running session behind an address such as `/notebooks/<id>/`, if it belongs to the user.
    pub async fn behind(uri: &str, owner: &User) -> laravel::Result<Option<Self>> {
        let id = uri
            .strip_prefix("/notebooks/")
            .and_then(|rest| rest.split(['/', '?']).next())
            .and_then(|id| Uuid::parse_str(id).ok());
        let Some(id) = id else { return Ok(None) };

        Self::query()
            .filter(Self::id.eq(id) & Self::owner_id.eq(owner.id) & Self::address.ne(""))
            .filter(Self::status.is_in(SessionStatus::ACTIVE))
            .with(Self::project)
            .first()
            .await
    }
}

fn is_notebook(path: &str) -> bool {
    let path = Path::new(path);

    path.starts_with("notebooks") && path.extension().is_some_and(|ending| ending == "py")
}
