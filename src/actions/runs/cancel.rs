use laravel::model::update;

use crate::models::Run;
use crate::support::Problem;

/// Stops a run. What waits is skipped now, and what is running notices it within a second or two.
pub async fn cancel(run: &mut Run) -> laravel::Result<()> {
    if !run.status.is_active() {
        return Err(Problem::new("run_ended", "The run has already ended").into());
    }

    update!(run {
        cancelled_at: laravel::now()
    })
    .await?;
    super::advance(run.id).await?;
    run.refresh().await
}
