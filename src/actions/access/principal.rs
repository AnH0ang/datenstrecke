use laravel::model::create;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::validation::invalid;

use crate::access::PrincipalKind;
use crate::actions::accounts::NewPerson;
use crate::models::{Group, Project, User, UserKind};
use crate::services::identity;
use crate::support::Problem;

/// Somebody who can hold a role.
#[expect(clippy::large_enum_variant, reason = "there is one of them at a time")]
#[derive(Clone, Debug)]
pub enum Principal {
    User(User),
    Group(Group),
}

impl Principal {
    /// Finds somebody by id, by the address of a person or by the name of a group.
    ///
    /// The last two may be new, because people get roles before they come for the first time.
    pub async fn find_or_expect(
        kind: PrincipalKind,
        principal: &str,
        project: Option<&Project>,
    ) -> laravel::Result<Self> {
        let id = Uuid::parse_str(principal).ok();

        match (kind, id) {
            (PrincipalKind::Group, Some(id)) => Ok(Self::Group(Group::find(id).await?.or_abort(404)?)),
            (PrincipalKind::Group, None) => Ok(Self::Group(Group::named(principal).await?)),
            (PrincipalKind::Person, None) if principal.contains('@') => Self::person(principal).await,
            (PrincipalKind::Person, Some(id)) => Self::user(id, UserKind::Person, None).await,
            // A service account is only known in its own project...
            (PrincipalKind::Service, Some(id)) => {
                Self::user(id, UserKind::Service, project.map(|project| project.id)).await
            }
            (PrincipalKind::Person | PrincipalKind::Service, None) => Err(laravel::abort(404)),
        }
    }

    /// The columns of a binding: a user or a group.
    pub fn ids(&self) -> (Option<Uuid>, Option<Uuid>) {
        match self {
            Self::User(user) => (Some(user.id), None),
            Self::Group(group) => (None, Some(group.id)),
        }
    }

    async fn user(id: Uuid, kind: UserKind, project: Option<Uuid>) -> laravel::Result<Self> {
        let found = User::query()
            .filter(User::id.eq(id) & User::kind.eq(kind) & User::project_id.eq(project))
            .first_or_fail()
            .await?;

        Ok(Self::User(found))
    }

    async fn person(address: &str) -> laravel::Result<Self> {
        if let Some(found) = User::first_where(User::email.eq(Some(address.to_lowercase()))).await? {
            return Ok(Self::User(found));
        }

        if identity::sign_up_open() {
            // An account without a password would only keep this person from signing up...
            let message = format!("{address} has no account. Ask them to sign up first");
            return Err(Problem::new("unknown_person", message).into());
        }

        Ok(Self::User(NewPerson::at(address).create().await?))
    }
}

impl Group {
    /// The longest name that a group can have.
    pub const LONGEST: usize = 150;

    /// The group with a name. It is made when there is none, also before anybody of it has signed in.
    pub async fn named(name: &str) -> laravel::Result<Self> {
        if name.is_empty() || name.chars().count() > Self::LONGEST {
            invalid!(principal => "The name of a group has 1 to 150 characters");
        }

        // Two people of a new group can come at once, which only the unique index survives...
        Self::first_or_create(Self::name.eq(name), create!(Self { .. })).await
    }
}
