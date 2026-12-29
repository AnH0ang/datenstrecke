use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use serde::Serialize;

use crate::access::Scope;
use crate::actions::access::{self, NewRole};
use crate::http::middleware::Caller;
use crate::http::resources::{RoleResource, ScopeResource};
use crate::models::Role;

#[derive(Serialize)]
pub struct Roles {
    roles: Vec<RoleResource>,
    scopes: Vec<ScopeResource>,
}

/// Every role and every scope. Signing in is enough, because roles are no secret.
pub async fn index() -> laravel::Result<Json<Roles>> {
    let roles = Role::on_offer().await?;

    Ok(Json(Roles {
        roles: roles.into_iter().map(RoleResource::from).collect(),
        scopes: Scope::ALL.iter().copied().map(ScopeResource::from).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct CreateRole {
    #[validate(required, max_length(64), regex(r"\A[-a-zA-Z0-9_]+\z"), unique(Role::name))]
    name: String,
    #[serde(default)]
    #[validate(max_length(200))]
    description: String,
    #[validate(required, max_items(100), each(required, max_length(64)))]
    scopes: Vec<String>,
}

/// Defines a role as a set of scopes. The caller has to hold each of them on the instance.
pub async fn store(caller: Caller, Valid(input): Valid<CreateRole>) -> laravel::Result<Created<RoleResource>> {
    let role = NewRole {
        name: input.name,
        description: input.description,
        scopes: input.scopes,
    };

    Ok(Created(role.create(&caller.grants).await?.into()))
}

#[laravel::input]
#[validate(authenticated)]
pub struct UpdateRole {
    #[validate(
        required,
        max_length(64),
        regex(r"\A[-a-zA-Z0-9_]+\z"),
        unique(Role::name, ignore = route("role")),
    )]
    name: String,
    #[serde(default)]
    #[validate(max_length(200))]
    description: String,
    #[validate(required, max_items(100), each(required, max_length(64)))]
    scopes: Vec<String>,
}

/// Replaces the name, description and scopes of a role for everybody who has it. Preset roles cannot be edited.
pub async fn update(
    role: Role,
    caller: Caller,
    Valid(input): Valid<UpdateRole>,
) -> laravel::Result<Json<RoleResource>> {
    let changed = NewRole {
        name: input.name,
        description: input.description,
        scopes: input.scopes,
    };

    Ok(Json(changed.replace(role, &caller.grants).await?.into()))
}

/// Deletes a role that nobody has any more. Preset roles cannot be deleted.
pub async fn destroy(role: Role) -> laravel::Result<NoContent> {
    access::delete_role(role).await?;

    Ok(NoContent)
}
