use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::{LanguageModel, LanguageModelConfig, LanguageModelKind};

#[derive(Clone, Debug, Serialize)]
pub struct LanguageModelResource {
    pub name: String,
    #[serde(rename = "type")]
    pub kind: LanguageModelKind,
    pub config: LanguageModelConfig,
    /// The names of the secrets that are set, and never their values.
    pub secrets: Vec<&'static str>,
    pub sees_rows: bool,
    pub tested_at: Option<Timestamp>,
    pub test_error: String,
}

impl From<LanguageModel> for LanguageModelResource {
    fn from(model: LanguageModel) -> Self {
        Self {
            secrets: model.secret_names(),
            name: model.name,
            kind: model.kind,
            config: model.config,
            sees_rows: model.sees_rows,
            tested_at: model.tested_at,
            test_error: model.test_error,
        }
    }
}
