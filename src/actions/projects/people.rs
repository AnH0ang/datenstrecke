use laravel::model::create;

use crate::access::Environments;
use crate::models::{Project, Role, RoleBinding, User, UserKind};

/// Makes somebody the administrator of a new project, and adds the account that its triggers run as.
pub async fn admit(project: &Project, administrator: &User) -> laravel::Result<()> {
    let account = create!(User {
        kind: UserKind::Service,
        name: "trigger",
        project_id: Some(project.id),
        built_in: true,
    })
    .await?;

    for (role, user, environments) in [
        ("admin", administrator, Environments::All),
        (Role::TRIGGER, &account, Environments::Prod),
    ] {
        let role = Role::query().filter(Role::name.eq(role)).first_or_fail().await?;
        create!(RoleBinding {
            role_id: role.id,
            user_id: Some(user.id),
            project_id: Some(project.id),
            environments,
        })
        .await?;
    }

    Ok(())
}
