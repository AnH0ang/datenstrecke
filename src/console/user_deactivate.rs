use laravel::console::{Console, command};

use crate::actions::accounts;
use crate::models::User;

/// Switch an account off. Its sessions and tokens end at once, and its roles stay.
#[command("user:deactivate")]
pub async fn user_deactivate(
    /// The e-mail address of the person.
    address: String,
    console: &mut Console,
) -> laravel::Result<()> {
    accounts::deactivate(&mut User::at(&address).await?).await?;
    console.success(format!("{address} cannot sign in any more."));

    Ok(())
}
