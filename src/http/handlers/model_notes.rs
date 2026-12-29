use laravel::prelude::*;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::actions::models;
use crate::http::middleware::Caller;
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
pub struct Note {
    /// Empty to take it back.
    #[validate(max_length(10_000))]
    text: Option<String>,
    #[serde(default)]
    #[validate(max_items(20), each(max_length(40)))]
    tags: Vec<String>,
}

#[derive(Serialize)]
pub struct Noted {
    text: String,
    tags: Vec<String>,
    editor: String,
    updated_at: Timestamp,
}

/// Writes a note about one version, and tags it.
pub async fn update(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
    caller: Caller,
    Valid(input): Valid<Note>,
) -> laravel::Result<Json<Noted>> {
    let version = project.model_version(&node, &fingerprint).await?.or_abort(404)?;
    let note = models::annotate(&version, &input.text.unwrap_or_default(), &input.tags, &caller.user).await?;

    Ok(Json(Noted {
        text: note.text,
        tags: note.tags.0,
        editor: caller.user.label().to_owned(),
        updated_at: note.updated_at,
    }))
}
