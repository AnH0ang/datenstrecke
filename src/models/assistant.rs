use std::collections::BTreeMap;

use laravel::crypt::Encrypted;
use laravel::db;
use laravel::model::model;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};

use super::ChatMessage;

/// A model that a project connects itself, and that the assistant talks to.
///
/// It is no [`Connection`](super::Connection), because the secrets of connections are handed to the code of the project.
#[model(route_key = "name")]
pub struct LanguageModel {
    pub id: Uuid,
    pub project_id: Uuid,
    pub name: String,
    #[column("type")]
    #[serde(rename = "type")]
    pub kind: LanguageModelKind,
    pub config: LanguageModelConfig,
    #[serde(skip)]
    pub secrets: Encrypted<LanguageModelSecrets>,
    /// Whether rows and single values may be sent to it, or only names and types.
    #[default]
    pub sees_rows: bool,
    pub tested_at: Option<Timestamp>,
    #[default]
    pub test_error: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}

/// The API that it speaks.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum LanguageModelKind {
    /// Everything with the Chat Completions API of `OpenAI`: Azure, `OpenRouter`, Ollama, vLLM and more.
    Openai,
    Anthropic,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize, db::Json)]
pub struct LanguageModelConfig {
    pub model: String,
    #[serde(default)]
    pub base_url: String,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize, db::Json)]
pub struct LanguageModelSecrets {
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub api_key: String,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub headers: BTreeMap<String, String>,
}

/// What one person and the assistant said to each other about a project. Nobody else can read it.
#[model]
pub struct Conversation {
    pub id: Uuid,
    pub project_id: Uuid,
    pub user_id: Uuid,
    pub messages: db::Json<Vec<ChatMessage>>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}

impl LanguageModel {
    /// The secrets that are set. Their values can never be read back.
    pub fn secret_names(&self) -> Vec<&'static str> {
        let secrets = &self.secrets;
        let set = [
            ("api_key", !secrets.api_key.is_empty()),
            ("headers", !secrets.headers.is_empty()),
        ];

        set.into_iter().filter(|(_, set)| *set).map(|(name, _)| name).collect()
    }
}
