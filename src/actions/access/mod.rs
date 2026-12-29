//! Who holds which role.

mod administrators;
mod bind;
mod ceiling;
mod invite;
mod principal;
mod roles;

pub use administrators::{administrate, keep_administrator};
pub use bind::{bind, unbind};
pub use ceiling::ceiling;
pub use invite::Invitation;
pub use principal::Principal;
pub use roles::{NewRole, delete_role};
