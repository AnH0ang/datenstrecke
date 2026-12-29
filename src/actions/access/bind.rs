use laravel::model::{FoundOrCreated, create};

use super::{Principal, keep_administrator};
use crate::access::Environments;
use crate::models::{Project, Role, RoleBinding};
use crate::support::Problem;

/// Gives a role to somebody, in a project or on the instance. The same one twice stays one.
pub async fn bind(
    role: &Role,
    principal: &Principal,
    project: Option<&Project>,
    environments: Environments,
) -> laravel::Result<RoleBinding> {
    if project.is_some() && role.is_instance_role() {
        return Err(Problem::new("instance_role", format!("{} is a role of the instance", role.name)).into());
    }

    let project_id = project.map(|project| project.id);

    if let Principal::User(user) = principal
        && user.project_id.is_some()
        && user.project_id != project_id
    {
        return Err(Problem::new("invalid", "A service account belongs to one project").into());
    }

    let (user_id, group_id) = principal.ids();
    let same = RoleBinding::role_id.eq(role.id)
        & RoleBinding::user_id.eq(user_id)
        & RoleBinding::group_id.eq(group_id)
        & RoleBinding::project_id.eq(project_id)
        & RoleBinding::environments.eq(environments);
    let found = RoleBinding::first_or_create(
        same,
        create!(RoleBinding {
            role_id: role.id,
            user_id,
            group_id,
            project_id,
            environments
        }),
    )
    .found_or_created()
    .await?;

    if matches!(found, FoundOrCreated::Created(_)) {
        tracing::info!(
            role = role.name,
            user = ?user_id,
            group = ?group_id,
            project = project.map(|project| project.slug.as_str()),
            ?environments,
            "role granted"
        );
    }

    Ok(found.into_model())
}

/// Takes a role away, unless nobody would administer the instance any more.
pub async fn unbind(binding: RoleBinding) -> laravel::Result<()> {
    let (role, user, group) = (binding.role_id, binding.user_id, binding.group_id);
    keep_administrator(async || binding.delete().await).await?;
    tracing::info!(%role, ?user, ?group, "role revoked");

    Ok(())
}
