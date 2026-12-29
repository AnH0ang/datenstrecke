use laravel::model::create;
use laravel::prelude::*;

use crate::access::{Environments, Grants, Scope, check_scopes};
use crate::actions::access::ceiling;
use crate::models::{Project, Token, User};
use crate::support::Problem;

/// A key for the command line or CI, with some of the scopes of its owner in one project.
pub struct NewToken {
    pub name: String,
    pub scopes: Vec<String>,
    pub days: i64,
}

impl NewToken {
    /// The token and its secret, which is shown once and stored as a digest.
    ///
    /// Whoever asks for a token of a service account gets no scope out of it that they do not hold themselves.
    pub async fn issue(self, owner: &User, project: &Project, giver: &Grants) -> laravel::Result<(Token, String)> {
        check_scopes(&self.scopes)?;
        let held = Grants::of(owner).await?;

        if let Some(scope) = self.scopes.iter().find(|scope| !held.cover(scope, &project.slug, "")) {
            let place = match Scope::ALL.iter().find(|known| known.name() == scope) {
                Some(known) if known.is_per_environment() => "in any environment",
                _ => "here",
            };
            let message = format!("{} does not hold {scope} {place}", owner.label());

            return Err(Problem::new("grant_ceiling", message).into());
        }

        for side in [Environments::Prod, Environments::Dev] {
            let covered = |scope: &&String| side.sides().iter().all(|place| held.cover(scope, &project.slug, place));
            let own: Vec<_> = self.scopes.iter().filter(covered).cloned().collect();
            ceiling(giver, &own, &project.slug, side)?;
        }

        let secret = format!("dst_{}", laravel::str::random(43));
        let mut token = create!(Token {
            user_id: owner.id,
            project_id: project.id,
            name: self.name,
            prefix: &secret[..10],
            digest: Token::digest_of(&secret),
            scopes: self.scopes,
            expires_at: laravel::now() + self.days.days(),
        })
        .await?;
        token.load((Token::user, Token::project)).await?;
        tracing::info!(project = project.slug, user = %owner.id, token = %token.id, "token created");

        Ok((token, secret))
    }
}
