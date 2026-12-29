use laravel::foundation::{self, Host};
use laravel::model::row;
use laravel::prelude::*;

use crate::models::Worker;

/// A queue worker says that it is there and which pools it serves. It does this every few seconds.
pub async fn speak_up() -> laravel::Result<()> {
    let Some(Host::Worker { queues, .. }) = foundation::host() else {
        return Ok(());
    };
    let host = whoami::hostname().unwrap_or_else(|_| "worker".to_owned());

    seen(&format!("{host}:{}", std::process::id()), queues).await
}

/// Remembers a worker, and forgets the ones that have been silent for an hour.
pub async fn seen(id: &str, pools: Vec<String>) -> laravel::Result<()> {
    let now = laravel::now();
    let worker = row!(Worker {
        id,
        pools,
        seen_at: now.timestamp()
    });
    Worker::upsert([worker], [Worker::id], (Worker::pools, Worker::seen_at)).await?;
    Worker::query()
        .filter(Worker::seen_at.lt((now - 1.hours()).timestamp()))
        .delete()
        .await?;

    Ok(())
}
