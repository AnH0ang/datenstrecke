use laravel::errors::public_message;
use laravel::model::update;

use crate::models::{NotebookSession, SessionStatus, Token};
use crate::support::Problem;

/// Writes down how a session has ended, unless that is known already, and takes its token back. `project` has to be
/// loaded.
pub async fn end(session: &NotebookSession, status: SessionStatus, commit: &str, error: &str) -> laravel::Result<()> {
    Token::query()
        .filter(Token::user_id.eq(session.owner_id) & Token::name.eq(session.token_name()))
        .delete()
        .await?;
    let open = NotebookSession::id.eq(session.id) & NotebookSession::status.is_in(SessionStatus::ACTIVE);
    update!(NotebookSession::query().filter(open) {
        status,
        commit,
        error: error.chars().take(500).collect::<String>(),
        address: "",
        ended_at: laravel::now(),
    })
    .await?;
    tracing::info!(session = %session.id, project = session.project.slug, ?status, error, "notebook session ended");

    Ok(())
}

/// What the owner of a session should know about an error.
pub fn reason(error: &laravel::Error) -> String {
    if let Some(problem) = error.downcast_ref::<Problem>() {
        return problem.reason().message.clone();
    }

    tracing::error!("A notebook session failed: {error}");

    public_message(error)
}
