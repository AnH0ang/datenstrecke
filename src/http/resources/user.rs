use laravel::str::Uuid;
use serde::Serialize;

use crate::models::{Group, User};

/// Somebody who is signed in.
#[derive(Serialize)]
pub struct UserResource {
    id: Uuid,
    email: String,
    name: String,
    groups: Vec<String>,
}

impl UserResource {
    pub async fn of(user: &User) -> laravel::Result<Self> {
        let groups = user.groups().query().order_by(Group::name).pluck(Group::name).await?;

        Ok(Self {
            id: user.id,
            email: user.address().to_owned(),
            name: user.label().to_owned(),
            groups,
        })
    }
}
