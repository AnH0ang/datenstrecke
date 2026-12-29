use std::collections::BTreeMap;

use laravel::crypt::Encrypted;
use laravel::model::{BelongsTo, HasMany, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::models::Project;

/// A name that flow files use. Where it leads depends on the environment.
#[model(route_key = "name")]
pub struct Connection {
    pub id: Uuid,
    pub project_id: Uuid,
    pub name: String,
    #[default]
    pub description: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub project: BelongsTo<Project>,
    #[has_many]
    pub bindings: HasMany<Binding>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum BindingKind {
    Prod,
    Dev,
}

/// What a connection means in `prod`, or in the environment of every branch.
#[model(table = "connection_bindings")]
pub struct Binding {
    pub id: Uuid,
    pub connection_id: Uuid,
    pub kind: BindingKind,
    /// Such as `s3` or `database`. The engine knows the types and their fields.
    pub driver: String,
    pub config: Value,
    #[serde(skip)]
    pub secrets: Encrypted<BTreeMap<String, String>>,
    pub tested_at: Option<Timestamp>,
    #[default]
    pub test_error: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum ChannelKind {
    Webhook,
    Slack,
    Email,
}

/// Where notifications go. The manifest refers to it by name.
#[model(route_key = "name")]
pub struct Channel {
    #[serde(skip)]
    pub id: Uuid,
    #[serde(skip)]
    pub project_id: Uuid,
    pub name: String,
    pub kind: ChannelKind,
    /// What is no secret about the address: the e-mail address, or the host of a webhook.
    #[default]
    pub target: String,
    #[serde(skip)]
    pub url: Option<Encrypted<String>>,
    pub sent_at: Option<Timestamp>,
    #[default]
    pub send_error: String,
    #[serde(skip)]
    pub created_at: Timestamp,
    #[serde(skip)]
    pub updated_at: Timestamp,
}
