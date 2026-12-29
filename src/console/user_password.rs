use laravel::console::{Console, command};
use laravel::hash::Password;

use crate::actions::accounts;
use crate::models::User;

/// Give a person a new password. This ends their sessions.
#[command("user:password")]
pub async fn user_password(
    /// The e-mail address of the person.
    address: String,
    console: &mut Console,
) -> laravel::Result<()> {
    let mut user = User::at(&address).await?;
    let password = console.password("New password").required(true).await?;
    accounts::set_password(&mut user, &Password::from(password)).await?;
    console.success(format!("{address} has a new password."));

    Ok(())
}
