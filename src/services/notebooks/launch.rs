use laravel::container::resolve;
use laravel::str::Uuid;
use laravel::task;

use super::Sessions;
use super::serve::serve;
use crate::config::EngineConfig;
use crate::models::{NotebookSession, SessionStatus};
use crate::services::runtime;

/// Starts the editor of a session: in the process that is there for it, or in this one.
pub async fn launch(session: Uuid) -> laravel::Result<()> {
    let address = laravel::config().section::<EngineConfig>().runtime_url.clone();

    match address {
        Some(address) => runtime::send(&address, "/runtime/notebooks", session).await.map(|_| ()),
        None => begin(session).await,
    }
}

/// The other end of [`launch`].
pub async fn receive(sent: &str) -> laravel::Result<()> {
    begin(runtime::receive(sent)?).await
}

/// The editor runs in the background. A server that shuts down waits until the changes in it are saved.
async fn begin(id: Uuid) -> laravel::Result<()> {
    let sessions = resolve::<Sessions>().await?;
    let session = NotebookSession::query()
        .filter(NotebookSession::id.eq(id) & NotebookSession::status.eq(SessionStatus::Starting))
        .with((NotebookSession::project, NotebookSession::owner))
        .first_or_fail()
        .await?;
    let Some(stop) = sessions.open(id) else {
        return Ok(());
    };

    task::background(async move {
        let ended = serve(session, &stop).await;
        sessions.close(id);

        ended
    })
}
