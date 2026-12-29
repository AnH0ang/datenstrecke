use std::sync::LazyLock;
use std::time::Duration;

use laravel::auth::social::{self, Driver, Profile, Tokens};
use laravel::http::client;
use laravel::prelude::*;
use moka::sync::Cache;
use serde::Deserialize;

use crate::config::SignIn;

/// The provider of the company, through `OpenID` Connect. It says itself where its pages are.
pub struct Company {
    /// Where the description of the provider is.
    address: String,
    /// Whether the operator vouches for its addresses, because the provider never says that one is verified.
    vouched: bool,
}

#[derive(Clone, Deserialize)]
struct Pages {
    #[serde(rename = "authorization_endpoint")]
    authorize: String,
    #[serde(rename = "token_endpoint")]
    token: String,
    #[serde(rename = "userinfo_endpoint")]
    user_info: String,
}

/// By the address of the description. A provider that moves its pages is asked again after an hour.
static PAGES: LazyLock<Cache<String, Pages>> = LazyLock::new(|| {
    Cache::builder()
        .max_capacity(8)
        .time_to_live(Duration::from_hours(1))
        .build()
});

impl Company {
    pub fn new(sign_in: &SignIn) -> Self {
        let server = sign_in.oidc_url.as_deref().unwrap_or_default().trim_end_matches('/');

        Self {
            address: if server.contains("/.well-known/") {
                server.to_owned()
            } else {
                format!("{server}/.well-known/openid-configuration")
            },
            vouched: sign_in.oidc_email_verified,
        }
    }

    /// Asks the provider where its pages are. Everything else in here relies on the answer.
    pub async fn discover(&self) -> laravel::Result<()> {
        if PAGES.contains_key(&self.address) {
            return Ok(());
        }

        let pages = client::get(&self.address)
            .timeout(10.seconds())
            .ensure_successful()
            .await?
            .json()?;
        PAGES.insert(self.address.clone(), pages);

        Ok(())
    }

    fn page(&self, choose: impl FnOnce(Pages) -> String) -> String {
        PAGES.get(&self.address).map_or_else(String::new, choose)
    }
}

impl Driver for Company {
    fn authorize_url(&self) -> String {
        self.page(|pages| pages.authorize)
    }

    fn token_url(&self) -> String {
        self.page(|pages| pages.token)
    }

    fn scopes(&self) -> &[&str] {
        &["openid", "profile", "email"]
    }

    async fn user(&self, tokens: &Tokens<'_>) -> Result<Profile, social::Error> {
        let mut profile = tokens.user_info(self.page(|pages| pages.user_info)).await?;

        if let Some(email) = &mut profile.email {
            email.verified |= self.vouched;
        }

        Ok(profile)
    }
}
