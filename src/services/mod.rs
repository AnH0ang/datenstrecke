//! What the application talks to: git repositories, the engine and its Python, notebooks, MLflow, identity providers.

pub mod engine;
pub mod folders;
pub mod git;
pub mod identity;
pub mod mlflow;
pub mod notebooks;
pub mod runtime;
pub mod smtp;
pub mod uploads;

use laravel::task;

/// Runs something that waits for a disk or computes for a while, without holding up other requests.
pub async fn blocking<T: Send + 'static>(
    work: impl FnOnce() -> laravel::Result<T> + Send + 'static,
) -> laravel::Result<T> {
    task::spawn_blocking(work).await?
}
