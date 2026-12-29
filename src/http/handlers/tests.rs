use laravel::prelude::*;
use serde_json::Value;

use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Question};

/// Runs the flow tests of a branch against their fixtures.
pub async fn store(project: Project, Environment(environment): Environment) -> laravel::Result<Json<Value>> {
    let situation = project.situation(&environment).await?;

    Ok(Json(engine::answer(situation, Question::Test).await?.value))
}
