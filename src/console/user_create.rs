use laravel::console::{Console, command};
use laravel::hash::Password;

use crate::actions::accounts::NewPerson;

/// Create an account for a person. It can do nothing until it is given a role.
#[command("user:create")]
pub async fn user_create(
    /// The e-mail address.
    address: String,
    /// The full name.
    #[arg(long, default_value = "")]
    name: String,
    console: &mut Console,
) -> laravel::Result<()> {
    let password = console
        .password("Password (empty for somebody who comes from an identity provider)")
        .default("")
        .await?;
    let person = NewPerson {
        name,
        password: (!password.is_empty()).then(|| Password::from(password)),
        ..NewPerson::at(&address)
    };
    let user = person.create().await?;
    console.success(format!("{} has an account.", user.address()));

    Ok(())
}
