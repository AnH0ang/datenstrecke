use laravel::auth::Auth;
use laravel::config::Section;
use laravel::hash::Password;
use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use serde::Serialize;

use crate::access::Scope;
use crate::config::SignIn;
use crate::http::middleware::Caller;
use crate::http::resources::UserResource;
use crate::models::{User, UserKind};
use crate::services::identity::{self, Way};
use crate::support::Problem;

#[derive(Serialize)]
pub struct Session {
    user: Option<UserResource>,
    instance_scopes: Vec<Scope>,
    password_sign_in: bool,
    sign_up: bool,
    providers: Vec<Way>,
}

#[derive(Serialize)]
pub struct SignedIn {
    user: UserResource,
}

impl SignedIn {
    pub async fn of(user: &User) -> laravel::Result<Self> {
        Ok(Self {
            user: UserResource::of(user).await?,
        })
    }
}

/// Who is signed in, and how a person can sign in.
pub async fn show(sign_in: Section<SignIn>, request: Request) -> laravel::Result<Json<Session>> {
    let caller = Caller::of(&request).await?;
    let user = match &caller {
        Some(caller) => Some(UserResource::of(&caller.user).await?),
        None => None,
    };

    Ok(Json(Session {
        user,
        instance_scopes: caller.map_or_else(Vec::new, |caller| caller.grants.effective("", "")),
        password_sign_in: sign_in.password,
        sign_up: identity::sign_up_open(),
        providers: identity::ways(),
    }))
}

#[laravel::input]
#[validate(anyone)]
pub struct Credentials {
    #[transform(lowercase)]
    #[validate(required, email)]
    email: String,
    #[validate(required)]
    password: Password,
}

/// Signs in with a password, where the installation allows it. The answer does not tell whether an account exists.
pub async fn store(
    sign_in: Section<SignIn>,
    auth: Auth<User>,
    Valid(input): Valid<Credentials>,
) -> laravel::Result<Created<SignedIn>> {
    if !sign_in.password {
        return Err(Problem::new("password_disabled", "Sign in through the identity provider").into());
    }

    let user = auth
        .validate(&input.email, &input.password)
        .await?
        .filter(|user| user.active && user.kind == UserKind::Person)
        .ok_or_else(|| Problem::new("wrong_credentials", "The e-mail address or the password is wrong"))?;
    auth.login(&user).await?;

    Ok(Created(SignedIn::of(&user).await?))
}

/// Signs out. Other sessions and the tokens of the caller stay valid.
pub async fn destroy(auth: Auth<User>) -> laravel::Result<NoContent> {
    auth.logout_current_device().await?;

    Ok(NoContent)
}
