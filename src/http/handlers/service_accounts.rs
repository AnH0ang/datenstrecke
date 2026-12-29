use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::actions::accounts;
use crate::http::resources::TokenResource;
use crate::models::{Project, Token, User, UserKind};

#[derive(Serialize)]
pub struct ServiceAccounts {
    accounts: Vec<Account>,
    tokens: Vec<TokenResource>,
}

#[derive(Serialize)]
struct Account {
    id: Uuid,
    name: String,
    built_in: bool,
    created_at: Timestamp,
}

/// The service accounts of a project, and their tokens without the secrets.
pub async fn index(project: Project) -> laravel::Result<Json<ServiceAccounts>> {
    let accounts = project.service_accounts().get().await?;
    let tokens = Token::query()
        .filter(Token::project_id.eq(project.id))
        .filter(Token::user.exists_where(User::kind.eq(UserKind::Service)))
        .with((Token::user, Token::project))
        .order_by(Token::id.desc())
        .get()
        .await?;

    Ok(Json(ServiceAccounts {
        accounts: accounts
            .into_iter()
            .map(|account| Account {
                id: account.id,
                name: account.name,
                built_in: account.built_in,
                created_at: account.created_at,
            })
            .collect(),
        tokens: tokens.iter().map(TokenResource::from).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct CreateAccount {
    #[validate(required, max_length(64))]
    name: String,
}

#[derive(Serialize)]
pub struct Made {
    id: Uuid,
    name: String,
}

/// Creates an account for a machine that works in a project. It can do nothing until it is given a role.
pub async fn store(project: Project, Valid(input): Valid<CreateAccount>) -> laravel::Result<Created<Made>> {
    let account = accounts::create_service_account(&project, &input.name).await?;

    Ok(Created(Made {
        id: account.id,
        name: account.name,
    }))
}

/// Switches a service account off, and deletes its tokens and roles. The one that triggers run as has to stay.
pub async fn destroy(project: Project, Params((_, id)): Params<(String, Uuid)>) -> laravel::Result<NoContent> {
    accounts::delete_service_account(find(&project, id).await?).await?;

    Ok(NoContent)
}

pub(super) async fn find(project: &Project, id: Uuid) -> laravel::Result<User> {
    project.service_accounts().filter(User::id.eq(id)).first_or_fail().await
}
