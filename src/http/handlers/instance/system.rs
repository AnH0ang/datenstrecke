use laravel::config::Section;
use laravel::db;
use laravel::prelude::*;
use serde::Serialize;

use crate::config::Paths;

#[derive(Serialize)]
pub struct System {
    version: &'static str,
    /// Without what stands before an `@`, which can be a password.
    store: String,
    snapshots: i64,
    bytes: i64,
    runs: i64,
}

/// The version of the installation, and what it holds.
pub async fn show(paths: Section<Paths>) -> laravel::Result<Json<System>> {
    let (snapshots, bytes, runs) =
        db::query!("SELECT count(*), coalesce(sum(size), 0)::int8, (SELECT count(*) FROM runs) FROM snapshots")
            .select_one_as::<(i64, i64, i64)>()
            .await?
            .unwrap_or_default();
    let store = paths.store.rsplit('@').next().unwrap_or_default().to_owned();

    Ok(Json(System {
        version: env!("CARGO_PKG_VERSION"),
        store,
        snapshots,
        bytes,
        runs,
    }))
}
