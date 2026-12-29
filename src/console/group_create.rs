use laravel::console::{Console, command};

use crate::models::Group;

/// Create a group. The groups of the identity provider appear by themselves.
#[command("group:create")]
pub async fn group_create(
    /// The name of the group.
    name: String,
    console: &mut Console,
) -> laravel::Result<()> {
    Group::named(&name).await?;
    console.success(format!("There is a group {name}."));

    Ok(())
}
