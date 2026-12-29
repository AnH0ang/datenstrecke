use laravel::auth::social::{self, Driver, Profile, Tokens};

/// Accounts at gitlab.com.
pub struct GitLab;

impl Driver for GitLab {
    fn authorize_url(&self) -> String {
        "https://gitlab.com/oauth/authorize".to_owned()
    }

    fn token_url(&self) -> String {
        "https://gitlab.com/oauth/token".to_owned()
    }

    fn scopes(&self) -> &[&str] {
        &["openid", "profile", "email"]
    }

    async fn user(&self, tokens: &Tokens<'_>) -> Result<Profile, social::Error> {
        tokens.user_info("https://gitlab.com/oauth/userinfo").await
    }
}
