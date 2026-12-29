use laravel::model::update;
use laravel::task;
use tokio::signal::unix::{SignalKind, signal};
use tokio::sync::Notify;

use super::Folder;
use super::editor::Editor;
use crate::access::branch_of;
use crate::actions::notebooks::{end, issue, keep, reason};
use crate::models::{NotebookSession, SessionStatus};
use crate::services::git::Repository;
use crate::services::{blocking, engine};

/// One session from its start to its end. `project` and `owner` have to be loaded.
pub async fn serve(session: NotebookSession, stop: &Notify) -> laravel::Result<()> {
    let folder = Folder::of(session.id)?;
    let opened = task::select! {
        opened = open(&session, &folder) => opened.map(Some),
        () = asked_to_end(stop) => Ok(None),
    };

    match opened {
        Ok(Some(mut editor)) => {
            task::select! {
                () = editor.ended() => {}
                () = asked_to_end(stop) => {}
            }

            editor.stop().await;

            match keep(&session, &folder).await {
                Ok(commit) => end(&session, SessionStatus::Stopped, &commit, "").await?,
                Err(error) => end(&session, SessionStatus::Stopped, "", &reason(&error)).await?,
            }
        }
        Ok(None) => end(&session, SessionStatus::Stopped, "", "").await?,
        Err(error) => end(&session, SessionStatus::Failed, "", &reason(&error)).await?,
    }

    blocking(move || folder.remove()).await
}

/// The first session of a project may install its environment, which takes minutes.
async fn open(session: &NotebookSession, folder: &Folder) -> laravel::Result<Editor> {
    let (slug, branch) = (session.project.slug.clone(), branch_of(&session.environment).to_owned());
    let (commit, python) = blocking(move || {
        let repository = Repository::open(&slug)?;
        let commit = repository.commit_id(&branch)?;
        let python = engine::environment::ensure(&repository.checkout(&commit)?)?;

        Ok((commit, python))
    })
    .await?;
    let (slug, copy) = (session.project.slug.clone(), folder.clone());
    blocking(move || copy.fill(&Repository::open(&slug)?, &commit)).await?;
    let token = issue(session).await?;
    let editor = Editor::start(session, &python, folder, &token).await?;
    let starting = NotebookSession::id.eq(session.id) & NotebookSession::status.eq(SessionStatus::Starting);
    update!(NotebookSession::query().filter(starting) {
        status: SessionStatus::Running,
        address: editor.address(),
    })
    .await?;
    tracing::info!(session = %session.id, project = session.project.slug, "notebook session started");

    Ok(editor)
}

/// Somebody stops the session, or the server shuts down.
async fn asked_to_end(stop: &Notify) {
    let shutdown = async {
        match (signal(SignalKind::terminate()), signal(SignalKind::interrupt())) {
            (Ok(mut terminate), Ok(mut interrupt)) => {
                task::select! {
                    _ = terminate.recv() => {}
                    _ = interrupt.recv() => {}
                }
            }
            _ => std::future::pending().await,
        }
    };

    task::select! {
        () = stop.notified() => {}
        () = shutdown => {}
    }
}
