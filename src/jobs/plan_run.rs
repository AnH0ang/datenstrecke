use laravel::queue::{Queueable, job};
use laravel::str::Uuid;

use crate::actions::runs;

/// Plans a run and asks for its first steps.
#[derive(Queueable)]
pub struct PlanRun {
    pub run_id: Uuid,
}

// The first plan of a project may install its Python environment.
#[job(name = "runs.plan", tries = 3, backoff = [5.seconds(), 30.seconds()], timeout = 30.minutes())]
impl PlanRun {
    async fn handle(self) -> laravel::Result<()> {
        runs::plan(self.run_id).await
    }

    async fn failed(self, error: &laravel::Error) -> laravel::Result<()> {
        runs::fail(self.run_id, &laravel::errors::public_message(error)).await
    }
}
