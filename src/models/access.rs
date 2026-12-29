use laravel::db::Json;
use laravel::model::{BelongsTo, HasMany, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};

use crate::access::{Environments, Scope};
use crate::models::{Group, Project, User};

/// A named set of scopes. A scope may be a pattern, such as `dataset:*`.
#[model]
pub struct Role {
    pub id: Uuid,
    pub name: String,
    #[default]
    pub description: String,
    pub scopes: Json<Vec<String>>,
    #[default]
    pub preset: bool,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[has_many]
    pub bindings: HasMany<RoleBinding>,
}

impl Role {
    /// The role that only triggers have, which nobody can hand out.
    pub const TRIGGER: &str = "trigger";
    /// The role that covers every scope, on the instance and in every project.
    pub const ADMINISTRATOR: &str = "instance-admin";

    /// Whether it holds a scope that only exists on the instance.
    pub fn is_instance_role(&self) -> bool {
        Scope::ALL
            .iter()
            .filter(|scope| scope.is_instance_only())
            .any(|scope| self.scopes.iter().any(|pattern| scope.is_covered_by(pattern)))
    }

    pub fn is_administrator(&self) -> bool {
        self.scopes
            .iter()
            .any(|pattern| Scope::InstanceAdmin.is_covered_by(pattern))
    }
}

/// Gives a role to a user or to a group, in one project or on the instance.
#[model]
pub struct RoleBinding {
    pub id: Uuid,
    pub role_id: Uuid,
    pub user_id: Option<Uuid>,
    pub group_id: Option<Uuid>,
    pub project_id: Option<Uuid>,
    pub environments: Environments,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub role: BelongsTo<Role>,
    #[belongs_to]
    pub user: BelongsTo<Option<User>>,
    #[belongs_to]
    pub group: BelongsTo<Option<Group>>,
    #[belongs_to]
    pub project: BelongsTo<Option<Project>>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum Outcome {
    Allowed,
    Denied,
    Failed,
}

/// Append-only. Names are copied, so an entry outlives what it is about.
#[model]
pub struct AuditEntry {
    pub id: i64,
    pub principal: String,
    pub token: String,
    pub operation: String,
    pub scope: String,
    pub project: String,
    pub environment: String,
    pub target: String,
    pub outcome: Outcome,
    #[serde(skip)]
    pub request_id: String,
    pub created_at: Timestamp,
}
