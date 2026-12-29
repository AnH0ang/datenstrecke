//! Where people come from: the identity provider of the company, and providers where anybody can have an account.

mod company;
mod gitlab;

pub use company::Company;
pub use gitlab::GitLab;

use laravel::auth::social::Provider;
use serde::Serialize;

use crate::config::SignIn;

/// The provider of the company. Its groups count, and it can vouch for an address.
pub const COMPANY: &str = "oidc";
pub const GITLAB: &str = "gitlab";

/// A way to sign in without a password.
#[derive(Debug, Serialize)]
pub struct Way {
    id: &'static str,
    name: String,
    /// Where a link of the sign-in page leads to.
    url: String,
}

/// The providers with a client, the one of the company first.
pub fn ways() -> Vec<Way> {
    let config = laravel::config();
    let sign_in = config.section::<SignIn>();
    let company = sign_in.oidc_url.as_ref().map(|_| (COMPANY, sign_in.oidc_name.as_str()));
    let public = [("google", "Google"), (GITLAB, "GitLab"), ("github", "GitHub")];

    company
        .into_iter()
        .chain(public)
        .filter(|(id, _)| config.social.client(id).is_some())
        .map(|(id, name)| Way {
            id,
            name: name.to_owned(),
            url: format!("/auth/{id}/redirect"),
        })
        .collect()
}

/// Whether a provider is among the ways to sign in.
pub fn is_open(provider: &Provider) -> bool {
    ways().iter().any(|way| provider.as_str() == way.id)
}

/// A provider makes the accounts itself. Next to it, a form would let anybody take the address of a colleague.
pub fn sign_up_open() -> bool {
    laravel::config().section::<SignIn>().password && ways().is_empty()
}
