use laravel::console::{Console, command};

use crate::actions::access::keep_administrator;
use crate::models::{Group, User};

/// Take a person out of a group.
#[command("group:remove")]
pub async fn group_remove(
    /// The name of the group.
    group: String,
    /// The e-mail address of the person.
    address: String,
    console: &mut Console,
) -> laravel::Result<()> {
    let user = User::at(&address).await?;
    let found = Group::known(&group).await?;
    keep_administrator(async || user.groups().detach(&found).await).await?;
    console.success(format!("{address} is not in {group}."));

    Ok(())
}
