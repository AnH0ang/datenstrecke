use laravel::hash::{self, Password};
use laravel::model::create;
use laravel::validation::Validate;

use super::secret::Unguessable;
use crate::models::{User, UserKind};

/// An account for a person. An address is enough for somebody who comes from a provider.
#[derive(Validate)]
pub struct NewPerson {
    #[validate(max_length(150))]
    pub name: String,
    #[validate(
        required,
        email,
        max_length(254),
        unique(User::email).message("No account can be made for this address"),
        label = "e-mail address",
    )]
    pub email: String,
    #[validate(Unguessable)]
    pub password: Option<Password>,
}

impl NewPerson {
    pub fn at(address: &str) -> Self {
        Self {
            name: String::new(),
            email: address.to_lowercase(),
            password: None,
        }
    }

    pub async fn create(self) -> laravel::Result<User> {
        self.validate().await?;
        let password = match &self.password {
            Some(password) => Some(hash::make(password).await?),
            None => None,
        };
        let user = create!(User {
            kind: UserKind::Person,
            name: self.name,
            email: Some(self.email),
            password,
        })
        .await?;
        tracing::info!(user = %user.id, "user created");

        Ok(user)
    }
}
