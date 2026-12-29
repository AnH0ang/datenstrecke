use laravel::prelude::*;
use serde::Serialize;
use serde_json::Value;

use crate::actions::models::{self, Description};
use crate::http::middleware::Caller;
use crate::http::resources::{CardResource, markdown};
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
/// A text that is empty arrives as nothing.
pub struct Card {
    #[validate(max_length(10_000))]
    purpose: Option<String>,
    #[validate(max_length(10_000))]
    limitations: Option<String>,
    #[validate(max_length(200))]
    contact: Option<String>,
}

/// Says what a model is for and where it must not be used.
pub async fn update(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    caller: Caller,
    Valid(input): Valid<Card>,
) -> laravel::Result<Json<CardResource>> {
    let description = Description {
        purpose: input.purpose.unwrap_or_default(),
        limitations: input.limitations.unwrap_or_default(),
        contact: input.contact.unwrap_or_default(),
    };
    let card = models::describe(&project, &node, description, &caller.user).await?;

    Ok(Json(CardResource {
        purpose: card.purpose,
        limitations: card.limitations,
        contact: card.contact,
        editor: caller.user.label().to_owned(),
        updated_at: Some(card.updated_at),
    }))
}

#[derive(Serialize)]
pub struct Exported {
    markdown: String,
}

/// The card of one version as Markdown, with its metrics, its data and what people wrote.
pub async fn export(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
) -> laravel::Result<Json<Exported>> {
    let (card, versions) = laravel::task::try_join!(
        project.model_card(&node),
        project.model_versions(&node, Some(&fingerprint))
    )?;
    let version = versions.into_iter().next().or_abort(404)?;
    let report = match version.evaluations.first() {
        Some(evaluation) => evaluation.manifest().first_or_fail().await?.manifest["report"].take(),
        None => Value::Null,
    };
    let card = card.map(Into::into).unwrap_or_default();

    Ok(Json(Exported {
        markdown: markdown(&project, &version, &card, &report),
    }))
}
