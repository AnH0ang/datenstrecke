use laravel::auth::social::Provider;
use laravel::auth::{Authenticatable, RememberToken};
use laravel::db::Json;
use laravel::hash::PasswordHash;
use laravel::model::{BelongsTo, BelongsToMany, Faker, HasMany, IntoCreate, create, factory, model};
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::models::Project;

/// A person, or an account for a machine that belongs to one project.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum UserKind {
    Person,
    Service,
}

#[model]
#[derive(Authenticatable)]
pub struct User {
    pub id: Uuid,
    pub kind: UserKind,
    pub name: String,
    pub email: Option<String>,
    #[serde(skip)]
    pub password: Option<PasswordHash>,
    #[serde(skip)]
    pub remember_token: Option<RememberToken>,
    pub project_id: Option<Uuid>,
    /// Whether it is the account that triggers run as, which every project has.
    #[default]
    pub built_in: bool,
    #[default]
    pub active: bool,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub project: BelongsTo<Option<Project>>,
    #[belongs_to_many]
    pub groups: BelongsToMany<Group>,
    #[has_many]
    pub tokens: HasMany<Token>,
}

impl User {
    /// How the person is called where others see it.
    pub fn label(&self) -> &str {
        if self.name.is_empty() {
            self.address()
        } else {
            &self.name
        }
    }

    pub fn address(&self) -> &str {
        self.email.as_deref().unwrap_or_default()
    }
}

#[factory(User)]
pub struct UserFactory;

impl UserFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<User> {
        create!(User {
            kind: UserKind::Person,
            name: fake.name(),
            email: Some(fake.unique().email().to_lowercase()),
            password: "password",
        })
    }
}

/// People who get their roles together. The groups of the identity provider are among them.
#[model]
pub struct Group {
    pub id: Uuid,
    pub name: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to_many]
    pub members: BelongsToMany<User>,
}

/// The account of a person at an identity provider.
#[model]
pub struct SocialAccount {
    pub id: Uuid,
    pub user_id: Uuid,
    pub provider: Provider,
    pub provider_id: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub user: BelongsTo<User>,
}

/// A key for the command line or CI. It carries some of the scopes of its owner, in one project.
#[model]
pub struct Token {
    pub id: Uuid,
    pub user_id: Uuid,
    pub project_id: Uuid,
    pub name: String,
    pub prefix: String,
    #[serde(skip)]
    pub digest: String,
    pub scopes: Json<Vec<String>>,
    pub expires_at: Timestamp,
    pub last_used_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub user: BelongsTo<User>,
    #[belongs_to]
    pub project: BelongsTo<Project>,
}

impl Token {
    /// What is stored of a secret, so that a leaked database opens nothing.
    pub fn digest_of(secret: &str) -> String {
        format!("{:x}", Sha256::digest(secret))
    }

    pub fn is_expired(&self) -> bool {
        self.expires_at <= laravel::now().timestamp()
    }
}
