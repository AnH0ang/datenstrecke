use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::str::Uuid;

use crate::actions::access;
use crate::http::handlers::members::{GiveRole, Members};
use crate::http::middleware::Caller;
use crate::http::resources::MemberResource;
use crate::models::RoleBinding;

/// The roles that were given on the instance, everybody who could get one, and the roles to choose from.
pub async fn index() -> laravel::Result<Json<Members>> {
    Ok(Json(Members::of(None).await?))
}

/// Gives a person or a group a role on the instance, where it counts in every project.
pub async fn store(caller: Caller, Valid(input): Valid<GiveRole>) -> laravel::Result<Created<MemberResource>> {
    Ok(Created(input.send(None, &caller).await?))
}

/// Takes away a role that was given on the instance, unless no administrator would be left.
pub async fn destroy(Params(id): Params<Uuid>) -> laravel::Result<NoContent> {
    let binding = RoleBinding::visible(None)
        .filter(RoleBinding::id.eq(id))
        .first_or_fail()
        .await?;
    access::unbind(binding).await?;

    Ok(NoContent)
}
