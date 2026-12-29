use laravel::console::{Console, command};

use crate::models::{Group, User};

/// Add a person to a group. The identity provider decides again at the next sign-in.
#[command("group:add")]
pub async fn group_add(
    /// The name of the group.
    group: String,
    /// The e-mail address of the person.
    address: String,
    console: &mut Console,
) -> laravel::Result<()> {
    let user = User::at(&address).await?;
    let found = Group::known(&group).await?;
    user.groups().attach_missing(&found).await?;
    console.success(format!("{address} is in {group}."));

    Ok(())
}
