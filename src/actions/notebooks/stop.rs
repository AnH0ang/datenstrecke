use laravel::container::resolve;
use laravel::model::update;

use crate::models::NotebookSession;
use crate::services::notebooks::Sessions;
use crate::support::Problem;

/// Asks a session to end. The process that has it saves the changes, and then writes down how it ended.
pub async fn stop(session: &mut NotebookSession) -> laravel::Result<()> {
    if !session.status.is_active() {
        return Err(Problem::new("session_ended", "The session has already stopped").into());
    }

    update!(session {
        stopped_at: laravel::now()
    })
    .await?;
    // Another process notices it within seconds.
    resolve::<Sessions>().await?.stop(session.id);

    Ok(())
}
