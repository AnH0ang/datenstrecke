use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::access::{Environments, PrincipalKind};
use crate::models::{Group, RoleBinding, User};

/// Somebody who can be given a role.
#[derive(Serialize)]
pub struct PrincipalResource {
    id: Uuid,
    kind: PrincipalKind,
    name: String,
    email: String,
}

impl From<&User> for PrincipalResource {
    fn from(user: &User) -> Self {
        Self {
            id: user.id,
            kind: user.kind.into(),
            name: user.label().to_owned(),
            email: user.address().to_owned(),
        }
    }
}

impl From<&Group> for PrincipalResource {
    fn from(group: &Group) -> Self {
        Self {
            id: group.id,
            kind: PrincipalKind::Group,
            name: group.name.clone(),
            email: String::new(),
        }
    }
}

/// A role that somebody has. The binding has its role, its user and its group loaded.
#[derive(Serialize)]
pub struct MemberResource {
    id: Uuid,
    role: String,
    role_id: Uuid,
    environments: Environments,
    kind: PrincipalKind,
    principal_id: Uuid,
    name: String,
    email: String,
    created_at: Timestamp,
}

impl MemberResource {
    /// Nothing for a binding of nobody, which the database does not allow.
    pub fn of(binding: &RoleBinding) -> Option<Self> {
        let principal = match (&*binding.user, &*binding.group) {
            (Some(user), _) => PrincipalResource::from(user),
            (None, Some(group)) => PrincipalResource::from(group),
            (None, None) => return None,
        };

        Some(Self {
            id: binding.id,
            role: binding.role.name.clone(),
            role_id: binding.role_id,
            environments: binding.environments,
            kind: principal.kind,
            principal_id: principal.id,
            name: principal.name,
            email: principal.email,
            created_at: binding.created_at,
        })
    }
}
