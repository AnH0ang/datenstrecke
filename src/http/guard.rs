use laravel::auth::RequestGuard;
use laravel::container::singleton;
use laravel::model::update;
use laravel::prelude::*;

use crate::access::Grants;
use crate::models::{Token, User};

/// The command line, CI and agents: `Authorization: Bearer dst_…`. A token works in one project only.
#[singleton]
pub struct ProjectTokens;

impl RequestGuard for ProjectTokens {
    type User = User;

    async fn user(&self, request: &mut Request) -> laravel::Result<Option<User>> {
        let Some(secret) = request.bearer_token() else {
            return Ok(None);
        };

        let token = Token::query()
            .filter(Token::digest.eq(Token::digest_of(secret)))
            .with((Token::user, Token::project))
            .first()
            .await?;
        let Some(mut token) = token.filter(|token| !token.is_expired() && token.user.active) else {
            return Err(laravel::abort_with(401, "The token is unknown, expired or revoked")
                .with_header("www-authenticate", "Bearer error=\"invalid_token\""));
        };

        // To the minute, so that a script does not write a row with every request...
        if token
            .last_used_at
            .is_none_or(|used| used < laravel::now().timestamp() - 1.minutes())
        {
            update!(token {
                last_used_at: laravel::now()
            })
            .quietly()
            .await?;
        }

        let user = User::clone(&token.user);
        let grants = Grants::of(&user).await?.limited_to(token);
        request.extensions_mut().insert(grants);

        Ok(Some(user))
    }
}
