//! The way to an identity provider and back. Whoever is not let in ends at the sign-in page.

use laravel::auth::Auth;
use laravel::auth::social::{self, Provider};
use laravel::config::Section;
use laravel::prelude::*;

use crate::actions::accounts;
use crate::config::{Administrator, SignIn};
use crate::models::User;
use crate::services::identity::{self, COMPANY, Company};

const REFUSED: &str = "/sign-in?refused=true";
/// The key in the session of the page to come back to.
const NEXT: &str = "sign_in.next";

#[laravel::query]
pub struct Destination {
    /// The page of the Studio to come back to.
    #[default]
    next: String,
}

pub async fn redirect(
    Params(provider): Params<Provider>,
    Query(destination): Query<Destination>,
    sign_in: Section<SignIn>,
    session: Session,
) -> laravel::Result<Redirect> {
    laravel::abort_if(!identity::is_open(&provider), 404)?;

    if is_local(&destination.next) {
        session.put(NEXT, &destination.next);
    } else {
        session.forget(NEXT);
    }

    if provider == COMPANY
        && let Err(error) = Company::new(&sign_in).discover().await
    {
        tracing::error!("the identity provider does not say where its pages are: {error}");
        return Ok(Redirect::to(REFUSED));
    }

    social::redirect(provider)
}

pub async fn callback(
    Params(provider): Params<Provider>,
    sign_in: Section<SignIn>,
    administrator: Section<Administrator>,
    auth: Auth<User>,
    session: Session,
) -> laravel::Result<Redirect> {
    laravel::abort_if(!identity::is_open(&provider), 404)?;

    if provider == COMPANY {
        Company::new(&sign_in).discover().await?;
    }

    let profile = match social::user(&provider).await {
        Ok(profile) => profile,
        Err(error) => {
            tracing::warn!(provider = provider.as_str(), "sign-in failed: {error}");
            return Ok(Redirect::to(REFUSED));
        }
    };
    let Some(user) = accounts::arrive(&profile, &sign_in, &administrator).await? else {
        return Ok(Redirect::to(REFUSED));
    };
    let next: Option<String> = session.pull(NEXT);
    auth.login(&user).await?;

    Ok(Redirect::to(next.unwrap_or_else(|| "/".to_owned())))
}

/// Whether an address stays on this site. Browsers read `//` and `/\` as the start of another one, and skip tabs.
fn is_local(address: &str) -> bool {
    address.starts_with('/')
        && !address.starts_with("//")
        && !address.contains('\\')
        && !address.contains(|sign: char| sign.is_control())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_sign_in_ends_on_this_site() {
        for address in ["/", "/projects/shop?env=prod#runs"] {
            assert!(is_local(address), "{address}");
        }

        for address in [
            "",
            "https://evil.test",
            "//evil.test",
            "/\\evil.test",
            "/\t/evil.test",
            "javascript:alert(1)",
        ] {
            assert!(!is_local(address), "{address}");
        }
    }
}
