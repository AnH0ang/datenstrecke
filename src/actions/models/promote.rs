use laravel::db;

use crate::actions::snapshots;
use crate::models::{Project, Snapshot, User};
use crate::support::Problem;

/// Makes a version the current one in an environment, or rolls back to one. Predictions use it from their next build on.
pub async fn promote(project: &Project, environment: &str, version: &Snapshot, actor: &User) -> laravel::Result<()> {
    if let Some(check) = version.held_back_in(environment).await? {
        let message = format!("This version failed a check in {environment}: {}", check.label);

        return Err(Problem::new("checks_failed", message).into());
    }

    db::transaction(async |_| snapshots::point(project, environment, version, actor).await).await
}
