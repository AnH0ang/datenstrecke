use laravel::prelude::*;
use serde::{Deserialize, Serialize};

use crate::models::UserKind;

/// Who can hold a role.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum PrincipalKind {
    Person,
    Service,
    Group,
}

impl From<UserKind> for PrincipalKind {
    fn from(kind: UserKind) -> Self {
        match kind {
            UserKind::Person => Self::Person,
            UserKind::Service => Self::Service,
        }
    }
}
