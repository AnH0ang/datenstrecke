use laravel::prelude::*;

use crate::models::Project;
use crate::queries::Change;

#[laravel::query]
pub struct Of {
    #[validate(required)]
    branch: String,
}

/// What a branch brings to `main`: files, datasets and transforms, and the conflicts that a person has to solve.
pub async fn show(project: Project, Query(of): Query<Of>) -> laravel::Result<Json<Change>> {
    Ok(Json(project.change(of.branch).await?))
}
