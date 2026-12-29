use laravel::console::{Console, command};

use super::holder::Holder;
use crate::actions::access::unbind;
use crate::models::RoleBinding;
use crate::support::Problem;

/// Take a role away from a person or a group. The last administrator of the instance stays.
#[command("role:revoke")]
pub async fn role_revoke(#[command(flatten)] holder: Holder, console: &mut Console) -> laravel::Result<()> {
    let found = holder.find().await?;
    let (user, group) = found.principal.ids();
    let binding = RoleBinding::visible(found.project.as_ref())
        .filter(RoleBinding::role_id.eq(found.role.id) & RoleBinding::environments.eq(found.environments))
        .filter(RoleBinding::user_id.eq(user) & RoleBinding::group_id.eq(group))
        .first()
        .await?
        .ok_or_else(|| {
            let message = format!("{} is not {}", holder.principal(), holder.describe());
            Problem::new("unknown_binding", message)
        })?;
    unbind(binding).await?;
    console.success(format!("{} is not {} any more.", holder.principal(), holder.describe()));

    Ok(())
}
