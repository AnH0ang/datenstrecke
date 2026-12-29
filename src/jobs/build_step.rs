use laravel::prelude::*;
use laravel::queue::{Attempt, Queueable, job};
use laravel::str::Uuid;

use crate::actions::runs::{self, Attempted};

/// Builds one step of a run, and then asks for the ones that waited for it.
///
/// How often and how long a step may try is written in its definition, and [`runs::execute`] keeps to that. The limits
/// here are for a worker that is gone in the middle of a step.
#[derive(Queueable)]
pub struct BuildStep {
    pub run_id: Uuid,
    pub node: String,
}

#[job(name = "runs.build_step", retry_for = 336.hours(), max_errors = 3, backoff = 10.seconds(), timeout = 168.hours())]
impl BuildStep {
    async fn handle(self, attempt: &Attempt) -> laravel::Result<()> {
        match runs::execute(self.run_id, &self.node).await? {
            Attempted::Done => runs::advance(self.run_id).await?,
            Attempted::Again => attempt.release(10.seconds()),
        }

        Ok(())
    }

    async fn failed(self, error: &laravel::Error) -> laravel::Result<()> {
        runs::fail_step(self.run_id, &self.node, &laravel::errors::public_message(error)).await
    }
}
