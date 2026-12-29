//! People, and the accounts of machines.

mod arrive;
mod person;
mod secret;
mod service;
mod switch;
mod tokens;

pub use arrive::arrive;
pub use person::NewPerson;
pub use secret::set_password;
pub use service::{create_service_account, delete_service_account};
pub use switch::{activate, deactivate};
pub use tokens::NewToken;
