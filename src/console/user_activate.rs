use laravel::console::{Console, command};

use crate::actions::accounts;
use crate::models::User;

/// Let a person sign in again, with the roles from before.
#[command("user:activate")]
pub async fn user_activate(
    /// The e-mail address of the person.
    address: String,
    console: &mut Console,
) -> laravel::Result<()> {
    accounts::activate(&mut User::at(&address).await?).await?;
    console.success(format!("{address} can sign in again."));

    Ok(())
}
