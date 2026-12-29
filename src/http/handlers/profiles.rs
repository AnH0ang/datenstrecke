use datenstrecke_engine::explore::{About, Exploration, Profile, Question as Asked};
use laravel::prelude::*;
use serde_json::Value;

use super::previews::Preview;
use crate::http::middleware::{Caller, Environment, Subject};
use crate::models::Project;
use crate::services::engine::{self, Question};

/// What the columns of a preview hold, and the steps that fit them. It takes what the preview takes.
pub async fn store(
    project: Project,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Preview>,
) -> laravel::Result<Response> {
    let (situation, request) = input.asked(&project, &caller, &environment).await?;
    let subject = Subject(request.node.clone());
    let answer = engine::answer(situation, Question::Profile(request)).await?;
    let mut response = Json(answer.value).into_response();
    response.extensions_mut().insert(subject);

    Ok(response)
}

/// Statistics of a dataset, computed now: for one without a snapshot, or with a snapshot from before them.
pub async fn show(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
) -> laravel::Result<Json<Value>> {
    let about = About {
        node,
        ..About::default()
    };

    Ok(Json(
        explored(&project, &environment, about, Asked::Profile(Profile::default())).await?,
    ))
}

/// Numbers about a dataset or a query.
pub(super) async fn explored(
    project: &Project,
    environment: &str,
    about: About,
    question: Asked,
) -> laravel::Result<Value> {
    let situation = project.situation(environment).await?;
    let mut value = engine::answer(situation, Question::Explore(Exploration { about, question }))
        .await?
        .value;

    // What was read is for the audit log.
    if let Some(entries) = value.as_object_mut() {
        entries.remove("datasets");
    }

    Ok(value)
}
