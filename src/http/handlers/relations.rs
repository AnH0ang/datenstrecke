use datenstrecke_engine::explore::{About, Question, Relations};
use laravel::prelude::*;
use serde_json::Value;

use super::profiles::explored;
use crate::http::middleware::Environment;
use crate::models::Project;

#[laravel::query]
pub struct Compared {
    /// Compares one column with every other one.
    #[default]
    target: String,
}

/// How strongly the columns of a dataset go together, pair by pair or for one target.
pub async fn index(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
    Query(Compared { target }): Query<Compared>,
) -> laravel::Result<Json<Value>> {
    let about = About {
        node,
        ..About::default()
    };

    Ok(Json(
        explored(&project, &environment, about, Question::Relations(Relations { target })).await?,
    ))
}
