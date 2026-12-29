use bytes::Bytes;
use laravel::http::NoContent;

use crate::services::{engine, notebooks};

/// Answers a question of another process of this application. See [`engine::answer`].
pub async fn answer(sent: String) -> laravel::Result<Bytes> {
    engine::serve(&sent).await
}

/// Starts the editor of a notebook for another process of this application. See [`notebooks::launch`].
pub async fn start(sent: String) -> laravel::Result<NoContent> {
    notebooks::receive(&sent).await?;

    Ok(NoContent)
}
