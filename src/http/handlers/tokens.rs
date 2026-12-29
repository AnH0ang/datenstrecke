use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use crate::actions::accounts::NewToken;
use crate::http::middleware::Caller;
use crate::http::resources::{NewTokenResource, TokenResource};
use crate::models::{Project, Token};
use crate::support::Problem;

#[derive(Serialize)]
pub struct Tokens {
    tokens: Vec<TokenResource>,
}

/// The personal tokens of the caller.
pub async fn index(caller: Caller) -> laravel::Result<Json<Tokens>> {
    let tokens = caller
        .user
        .tokens()
        .with((Token::user, Token::project))
        .order_by(Token::id.desc())
        .get()
        .await?;

    Ok(Json(Tokens {
        tokens: tokens.iter().map(TokenResource::from).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct CreateToken {
    #[validate(required, max_length(64))]
    name: String,
    #[validate(required, max_items(100), each(required, max_length(64)))]
    scopes: Vec<String>,
    #[serde(default = "days")]
    #[validate(between(1, 365))]
    days: i64,
    #[validate(required)]
    project: String,
}

const fn days() -> i64 {
    90
}

/// Creates a personal token for one project, with scopes that the caller holds there.
///
/// Only this answer holds the secret. A token cannot create tokens, so this takes a session.
pub async fn store(caller: Caller, Valid(input): Valid<CreateToken>) -> laravel::Result<Created<NewTokenResource>> {
    if caller.grants.token().is_some() {
        return Err(Problem::new("needs_session", "A token cannot create tokens").into());
    }

    // Whoever has no role in a project does not learn that there is one...
    laravel::abort_if(caller.grants.effective(&input.project, "").is_empty(), 404)?;
    let project = Project::query()
        .filter(Project::slug.eq(&input.project))
        .first_or_fail()
        .await?;
    let wanted = NewToken {
        name: input.name,
        scopes: input.scopes,
        days: input.days,
    };
    let (token, secret) = wanted.issue(&caller.user, &project, &caller.grants).await?;

    Ok(Created(NewTokenResource {
        token: (&token).into(),
        secret,
    }))
}

/// Revokes a personal token of the caller, which stops working at once.
pub async fn destroy(caller: Caller, Params(id): Params<Uuid>) -> laravel::Result<NoContent> {
    let token = caller.user.tokens().filter(Token::id.eq(id)).first_or_fail().await?;
    token.delete().await?;

    Ok(NoContent)
}
