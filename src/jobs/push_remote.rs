use laravel::queue::{Queueable, job};
use laravel::str::Uuid;

use crate::actions::projects;
use crate::models::Project;

/// Copies the branches of a project to its git host, so that nobody waits for the network after a publish.
#[derive(Queueable)]
pub struct PushRemote {
    pub project_id: Uuid,
}

#[job(name = "projects.push", timeout = 5.minutes())]
impl PushRemote {
    async fn handle(self) -> laravel::Result<()> {
        match Project::find(self.project_id).await? {
            Some(mut project) => projects::push(&mut project).await,
            None => Ok(()),
        }
    }
}
