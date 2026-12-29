use laravel::container::Inject;
use laravel::db;
use laravel::model::update;
use laravel::prelude::*;

use super::{Folder, LONGEST, Sessions};
use crate::actions::notebooks::{end, keep, reason};
use crate::models::{NotebookSession, SessionStatus};
use crate::services::blocking;

/// Runs every few seconds in each server. The sessions of this process say that they are alive, and the ones that have
/// to end are stopped.
pub async fn watch(sessions: Inject<Sessions>) -> laravel::Result<()> {
    let mine = sessions.ids();

    if mine.is_empty() {
        return Ok(());
    }

    update!(NotebookSession::query().filter(NotebookSession::id.is_in(mine.clone())) {
        seen_at: laravel::now(),
    })
    .await?;
    let going = NotebookSession::query()
        .filter(NotebookSession::id.is_in(mine.clone()) & NotebookSession::status.is_in(SessionStatus::ACTIVE))
        .filter(NotebookSession::stopped_at.is_null())
        .filter(NotebookSession::created_at.gt(laravel::now().minus(LONGEST.hours())))
        .pluck(NotebookSession::id)
        .await?;

    for id in mine.into_iter().filter(|id| !going.contains(id)) {
        sessions.stop(id);
    }

    Ok(())
}

/// Ends the sessions that no process has any more, such as after a crash.
pub async fn bury() -> laravel::Result<()> {
    let silent = laravel::now().minus(30.seconds());
    let forgotten = laravel::now().minus(2.minutes()).timestamp();

    db::transaction(async |_| {
        let lost = NotebookSession::query()
            .filter(NotebookSession::status.is_in(SessionStatus::ACTIVE))
            .filter(db::raw!("coalesce(seen_at, created_at) < {silent}"))
            .with((NotebookSession::project, NotebookSession::owner))
            .lock_for_update()
            .skip_locked()
            .get()
            .await?;

        for session in lost {
            let folder = Folder::of(session.id)?;
            let place = folder.clone();

            if blocking(move || Ok(place.commit().is_some())).await? {
                // What somebody changed in it is still on this disk.
                match keep(&session, &folder).await {
                    Ok(commit) => end(&session, SessionStatus::Stopped, &commit, "").await?,
                    Err(error) => end(&session, SessionStatus::Stopped, "", &reason(&error)).await?,
                }

                blocking(move || folder.remove()).await?;
            } else if session.seen_at.unwrap_or(session.created_at) < forgotten {
                // The process that has the folder had its time to come back.
                end(
                    &session,
                    SessionStatus::Failed,
                    "",
                    "The server of this notebook has ended",
                )
                .await?;
            }
        }

        Ok(())
    })
    .await
}
