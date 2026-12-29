use laravel::console::{Console, command};

use crate::actions::access::keep_administrator;
use crate::models::Group;

/// Delete a group with its roles. Its members keep their accounts.
#[command("group:delete")]
pub async fn group_delete(
    /// The name of the group.
    name: String,
    console: &mut Console,
) -> laravel::Result<()> {
    let group = Group::known(&name).await?;
    keep_administrator(async || group.delete().await).await?;
    console.success(format!("The group {name} is gone."));

    Ok(())
}
