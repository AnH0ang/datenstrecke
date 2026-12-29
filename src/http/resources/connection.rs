use laravel::time::Timestamp;
use serde::Serialize;
use serde_json::Value;

use crate::models::{Binding, BindingKind, Connection};

/// A connection with its bindings, which have to be loaded.
#[derive(Serialize)]
pub struct ConnectionResource {
    name: String,
    description: String,
    bindings: Vec<BindingResource>,
    /// The datasets on `main` that live in it.
    used_by: Vec<String>,
}

#[derive(Serialize)]
struct BindingResource {
    kind: BindingKind,
    #[serde(rename = "type")]
    driver: String,
    config: Value,
    /// The names of the secrets that are set. Their values can never be read back.
    secrets: Vec<String>,
    tested_at: Option<Timestamp>,
    test_error: String,
}

impl ConnectionResource {
    pub fn new(connection: &Connection, used_by: Vec<String>) -> Self {
        Self {
            name: connection.name.clone(),
            description: connection.description.clone(),
            bindings: connection.bindings.iter().map(BindingResource::from).collect(),
            used_by,
        }
    }
}

impl From<&Binding> for BindingResource {
    fn from(binding: &Binding) -> Self {
        Self {
            kind: binding.kind,
            driver: binding.driver.clone(),
            config: binding.config.clone(),
            secrets: binding.secrets.keys().cloned().collect(),
            tested_at: binding.tested_at,
            test_error: binding.test_error.clone(),
        }
    }
}
