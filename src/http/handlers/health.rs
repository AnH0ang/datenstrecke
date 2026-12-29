use laravel::prelude::*;

use crate::http::middleware::Environment;
use crate::models::Project;
use crate::queries::Health;

/// The last run of an environment, and how many checks fail and approvals wait in it. Warnings are not counted.
pub async fn show(project: Project, Environment(environment): Environment) -> laravel::Result<Json<Health>> {
    let mut found = Health::of(&[project.id], &environment).await?;

    Ok(Json(found.remove(&project.id).unwrap_or_default()))
}
