use laravel::str::Uuid;
use serde::Serialize;

use crate::access::Scope;
use crate::models::Role;

#[derive(Serialize)]
pub struct RoleResource {
    id: Uuid,
    name: String,
    description: String,
    scopes: Vec<String>,
    preset: bool,
    /// Whether it can only be given on the instance.
    instance: bool,
}

impl From<Role> for RoleResource {
    fn from(role: Role) -> Self {
        Self {
            instance: role.is_instance_role(),
            id: role.id,
            name: role.name,
            description: role.description,
            scopes: role.scopes.to_vec(),
            preset: role.preset,
        }
    }
}

/// A scope, and where it counts.
#[derive(Serialize)]
pub struct ScopeResource {
    scope: Scope,
    description: &'static str,
    per_environment: bool,
    instance_only: bool,
}

impl From<Scope> for ScopeResource {
    fn from(scope: Scope) -> Self {
        Self {
            scope,
            description: scope.description(),
            per_environment: scope.is_per_environment(),
            instance_only: scope.is_instance_only(),
        }
    }
}
