use laravel::model::create;
use laravel::prelude::*;

use crate::access::Scope;
use crate::models::{NotebookSession, Token};
use crate::services::notebooks::LONGEST;

/// Reading is all that the code of a notebook can do with the project.
const SCOPES: [Scope; 5] = [
    Scope::ProjectRead,
    Scope::FlowRead,
    Scope::DatasetRead,
    Scope::DatasetExport,
    Scope::ModelRead,
];

/// Gives a session a token of its own, for the package inside of the notebook. It carries no more than its owner may,
/// and goes when the session ends.
pub async fn issue(session: &NotebookSession) -> laravel::Result<String> {
    let secret = format!("dst_{}", laravel::str::random(43));
    create!(Token {
        user_id: session.owner_id,
        project_id: session.project_id,
        name: session.token_name(),
        prefix: &secret[..10],
        digest: Token::digest_of(&secret),
        scopes: SCOPES.map(|scope| scope.name().to_owned()).to_vec(),
        expires_at: laravel::now().plus(LONGEST.hours()),
    })
    .await?;

    Ok(secret)
}
