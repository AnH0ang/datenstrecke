use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::Token;

/// A token without its secret. It has its user and its project loaded.
#[derive(Serialize)]
pub struct TokenResource {
    id: Uuid,
    name: String,
    prefix: String,
    owner: String,
    owner_id: Uuid,
    project: String,
    scopes: Vec<String>,
    created_at: Timestamp,
    expires_at: Timestamp,
    last_used_at: Option<Timestamp>,
    expired: bool,
}

impl From<&Token> for TokenResource {
    fn from(token: &Token) -> Self {
        Self {
            id: token.id,
            name: token.name.clone(),
            prefix: token.prefix.clone(),
            owner: token.user.label().to_owned(),
            owner_id: token.user_id,
            project: token.project.slug.clone(),
            scopes: token.scopes.to_vec(),
            created_at: token.created_at,
            expires_at: token.expires_at,
            last_used_at: token.last_used_at,
            expired: token.is_expired(),
        }
    }
}

/// The only answer that has the secret of a token.
#[derive(Serialize)]
pub struct NewTokenResource {
    pub token: TokenResource,
    pub secret: String,
}
