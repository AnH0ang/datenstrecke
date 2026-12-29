use laravel::db;
use laravel::model::create;

use super::{end, reason};
use crate::access::branch_of;
use crate::models::{NotebookSession, Project, SessionStatus, User};
use crate::services::git::Repository;
use crate::services::{blocking, notebooks};

/// Opens a notebook in an editor. A person has one session per notebook, so an open one is returned as it is.
pub async fn start(project: &Project, environment: &str, path: &str, actor: &User) -> laravel::Result<NotebookSession> {
    let (slug, branch, file) = (project.slug.clone(), branch_of(environment).to_owned(), path.to_owned());
    blocking(move || Repository::open(&slug)?.text(&branch, &file)).await?;

    let (session, is_new) = db::transaction(async |_| {
        // Two requests at the same time would open two.
        User::query()
            .filter(User::id.eq(actor.id))
            .lock_for_update()
            .first_or_fail()
            .await?;
        let open = project
            .notebook_sessions()
            .filter(NotebookSession::environment.eq(environment) & NotebookSession::path.eq(path))
            .filter(NotebookSession::owner_id.eq(actor.id) & NotebookSession::status.is_in(SessionStatus::ACTIVE))
            .with(NotebookSession::project)
            .first()
            .await?;

        if let Some(open) = open {
            return Ok((open, false));
        }

        let session = create!(NotebookSession {
            project,
            environment,
            path,
            owner_id: actor.id,
            status: SessionStatus::Starting,
        })
        .await?;

        Ok((session, true))
    })
    .await?;

    if is_new && let Err(error) = notebooks::launch(session.id).await {
        // Without this the session would count as open, and nobody could start another one.
        end(&session, SessionStatus::Failed, "", &reason(&error)).await?;

        return Err(error);
    }

    Ok(session)
}
