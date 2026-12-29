use std::collections::BTreeMap;

use laravel::http::NoContent;
use laravel::prelude::*;
use serde::Serialize;

use crate::actions::assistant::{self, Given};
use crate::http::resources::LanguageModelResource;
use crate::models::{LanguageModel, LanguageModelConfig, LanguageModelKind, LanguageModelSecrets, Project};

#[derive(Serialize)]
pub struct LanguageModels {
    language_models: Vec<LanguageModelResource>,
}

/// The language models that the assistant of a project can use.
pub async fn index(project: Project) -> laravel::Result<Json<LanguageModels>> {
    let models = project
        .language_models()
        .order_by(LanguageModel::name.asc())
        .get()
        .await?;

    Ok(Json(LanguageModels {
        language_models: models.into_iter().map(Into::into).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct Settings {
    #[serde(rename = "type")]
    kind: LanguageModelKind,
    /// The name that the server knows it by.
    #[validate(required, max_length(200))]
    model: String,
    #[validate(max_length(500))]
    base_url: Option<String>,
    #[validate(max_length(2000))]
    api_key: Option<String>,
    /// Sent with every request.
    #[serde(default)]
    #[validate(max_items(20), each(required, max_length(2000)))]
    headers: BTreeMap<String, String>,
    /// Whether rows and values may be sent to it.
    #[serde(default)]
    sees_rows: bool,
}

/// Connects a language model. A secret that is left out keeps its value, as long as the address is the same.
pub async fn update(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Valid(input): Valid<Settings>,
) -> laravel::Result<Json<LanguageModelResource>> {
    let given = Given {
        kind: input.kind,
        config: LanguageModelConfig {
            model: input.model,
            base_url: input.base_url.unwrap_or_default(),
        },
        secrets: LanguageModelSecrets {
            api_key: input.api_key.unwrap_or_default(),
            headers: input.headers,
        },
        sees_rows: input.sees_rows,
    };
    let model = assistant::connect(&project, &name, given).await?;

    Ok(Json(model.into()))
}

/// Disconnects a language model and forgets its secrets. The conversations with it stay.
pub async fn destroy(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<NoContent> {
    project.language_model(&name).await?.delete().await?;

    Ok(NoContent)
}

#[derive(Serialize)]
pub struct Tested {
    ok: bool,
    error: String,
}

/// Asks the model to use a tool, which is what the assistant needs it for.
pub async fn test(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<Json<Tested>> {
    let error = assistant::test(project.language_model(&name).await?).await?;

    Ok(Json(Tested {
        ok: error.is_empty(),
        error,
    }))
}
