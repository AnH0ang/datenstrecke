use laravel::queue::{Queueable, job};

use crate::actions::snapshots;
use crate::models::Project;

/// Deletes what no project needs any more.
#[derive(Queueable)]
pub struct CollectSnapshots;

#[job(name = "snapshots.collect", unique_for = 1.hours(), timeout = 1.hours())]
impl CollectSnapshots {
    async fn handle(self) -> laravel::Result<()> {
        for project in Project::all().await? {
            snapshots::collect(&project).await?;
        }

        Ok(())
    }
}
