use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::str::Uuid;

use super::service_accounts::find;
use crate::actions::accounts::NewToken;
use crate::http::middleware::Caller;
use crate::http::resources::NewTokenResource;
use crate::models::{Project, Token, User, UserKind};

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
}

const fn days() -> i64 {
    90
}

/// Creates a token for a service account, with scopes that the account holds. Only this answer has the secret.
pub async fn store(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    caller: Caller,
    Valid(input): Valid<CreateToken>,
) -> laravel::Result<Created<NewTokenResource>> {
    let account = find(&project, id).await?;
    let wanted = NewToken {
        name: input.name,
        scopes: input.scopes,
        days: input.days,
    };
    let (token, secret) = wanted.issue(&account, &project, &caller.grants).await?;

    Ok(Created(NewTokenResource {
        token: (&token).into(),
        secret,
    }))
}

/// Revokes a token of a service account, which stops working at once.
pub async fn destroy(project: Project, Params((_, id)): Params<(String, Uuid)>) -> laravel::Result<NoContent> {
    let token = Token::query()
        .filter(Token::id.eq(id) & Token::project_id.eq(project.id))
        .filter(Token::user.exists_where(User::kind.eq(UserKind::Service)))
        .first_or_fail()
        .await?;
    token.delete().await?;

    Ok(NoContent)
}
