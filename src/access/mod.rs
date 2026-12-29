//! Who may do what. Roles are sets of scopes, bound to people, groups and service accounts.

mod grants;
mod presets;
mod principal;
mod scope;

pub use grants::{Environments, Grants, Reach};
pub use presets::{PRESETS, Preset};
pub use principal::PrincipalKind;
pub use scope::{Scope, check_scopes};

use crate::services::git::MAIN;

/// The environment that follows the branch `main`.
pub const PROD: &str = "prod";

/// `prod` follows `main`. Every other environment is named after its branch.
pub fn branch_of(environment: &str) -> &str {
    if environment == PROD { MAIN } else { environment }
}

pub fn environment_of(branch: &str) -> &str {
    if branch == MAIN { PROD } else { branch }
}
