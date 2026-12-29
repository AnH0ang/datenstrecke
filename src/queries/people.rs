use laravel::db;

use crate::models::{Group, Project, User, UserKind};
use crate::support::Problem;

impl User {
    /// The person with an address, for the operator.
    pub async fn at(address: &str) -> laravel::Result<Self> {
        let found = Self::first_where(Self::email.eq(Some(address.to_lowercase()))).await?;

        Ok(found.ok_or_else(|| Problem::new("unknown_person", format!("No account with the address {address}")))?)
    }

    /// Everybody who can sign in.
    pub fn people() -> db::Builder<Self> {
        Self::query()
            .filter(Self::kind.eq(UserKind::Person) & Self::active.eq(true))
            .order_by(Self::email)
    }
}

impl Group {
    /// The group with a name, for the operator.
    pub async fn known(name: &str) -> laravel::Result<Self> {
        let found = Self::first_where(Self::name.eq(name)).await?;

        Ok(found.ok_or_else(|| Problem::new("unknown_group", format!("No group {name}")))?)
    }
}

impl Project {
    /// The accounts of machines that work in this project.
    pub fn service_accounts(&self) -> db::Builder<User> {
        User::query()
            .filter(User::kind.eq(UserKind::Service) & User::project_id.eq(Some(self.id)) & User::active.eq(true))
            .order_by(User::name)
    }
}
