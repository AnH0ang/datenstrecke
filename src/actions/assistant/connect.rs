use std::sync::LazyLock;

use laravel::db;
use laravel::model::{create, update};
use regex::Regex;

use crate::ai::Provider;
use crate::models::{LanguageModel, LanguageModelConfig, LanguageModelKind, LanguageModelSecrets, Project};
use crate::support::Problem;

/// What somebody has filled in about a language model. An empty secret keeps the one that is there.
pub struct Given {
    pub kind: LanguageModelKind,
    pub config: LanguageModelConfig,
    pub secrets: LanguageModelSecrets,
    pub sees_rows: bool,
}

/// Connects a language model, or changes one.
pub async fn connect(project: &Project, name: &str, given: Given) -> laravel::Result<LanguageModel> {
    static NAME: LazyLock<Regex> = LazyLock::new(|| Regex::new("^[a-z][a-z0-9_-]{0,63}$").expect("a valid pattern"));

    if !NAME.is_match(name) {
        return Err(Problem::new("invalid_name", "Use lower-case letters, digits, - and _").into());
    }

    db::transaction(async |_| {
        let known = project
            .language_models()
            .filter(LanguageModel::name.eq(name))
            .lock_for_update()
            .first()
            .await?;
        let secrets = kept(known.as_ref(), &given);
        Provider::new(given.kind, &given.config, &secrets)?;

        let Some(mut known) = known else {
            return create!(LanguageModel {
                project_id: project.id,
                name,
                kind: given.kind,
                config: given.config,
                secrets,
                sees_rows: given.sees_rows,
            })
            .await;
        };
        update!(known {
            kind: given.kind,
            config: given.config,
            secrets,
            sees_rows: given.sees_rows,
            tested_at: None,
            test_error: "",
        })
        .await?;

        Ok(known)
    })
    .await
}

/// The secrets after a change. A key goes to nobody but the server that it was given for. Otherwise whoever may change
/// the address could have it sent to a server of their own.
fn kept(known: Option<&LanguageModel>, given: &Given) -> LanguageModelSecrets {
    let same = known.filter(|known| known.kind == given.kind && known.config.base_url == given.config.base_url);
    let known = same.map_or_default(|known| LanguageModelSecrets::clone(&known.secrets));

    LanguageModelSecrets {
        api_key: Some(given.secrets.api_key.clone())
            .filter(|key| !key.is_empty())
            .unwrap_or(known.api_key),
        headers: Some(given.secrets.headers.clone())
            .filter(|headers| !headers.is_empty())
            .unwrap_or(known.headers),
    }
}
