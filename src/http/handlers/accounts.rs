use laravel::auth::Auth;
use laravel::hash::Password;
use laravel::http::Created;
use laravel::prelude::*;

use super::session::SignedIn;
use crate::actions::accounts::NewPerson;
use crate::models::User;
use crate::services::identity;
use crate::support::Problem;

#[laravel::input]
#[validate(anyone)]
pub struct SignUp {
    #[validate(required, max_length(150))]
    name: String,
    #[transform(lowercase)]
    #[validate(required, email, max_length(150))]
    email: String,
    #[validate(required)]
    password: Password,
}

/// Signs up and in with a password. The account sees no project until somebody gives it a role.
pub async fn store(auth: Auth<User>, Valid(input): Valid<SignUp>) -> laravel::Result<Created<SignedIn>> {
    if !identity::sign_up_open() {
        return Err(Problem::new("sign_up_closed", "Accounts come from the identity provider").into());
    }

    let person = NewPerson {
        name: input.name,
        email: input.email,
        password: Some(input.password),
    };
    let user = person.create().await?;
    auth.login(&user).await?;

    Ok(Created(SignedIn::of(&user).await?))
}
