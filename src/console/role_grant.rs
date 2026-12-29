use laravel::console::{Console, command};

use super::holder::Holder;
use crate::actions::access::bind;

/// Give a role to a person or a group, on the instance or in a project.
#[command("role:grant")]
pub async fn role_grant(#[command(flatten)] holder: Holder, console: &mut Console) -> laravel::Result<()> {
    let found = holder.find().await?;
    bind(
        &found.role,
        &found.principal,
        found.project.as_ref(),
        found.environments,
    )
    .await?;
    console.success(format!("{} is {}.", holder.principal(), holder.describe()));

    Ok(())
}
