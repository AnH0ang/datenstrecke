use laravel::db;
use laravel::model::{create, update};
use laravel::validation::invalid;

use crate::models::{Project, RoleBinding, User, UserKind};
use crate::support::Problem;

/// Makes an account for a machine. It can do nothing until it is given a role.
pub async fn create_service_account(project: &Project, name: &str) -> laravel::Result<User> {
    if project.service_accounts().filter(User::name.eq(name)).exists().await? {
        invalid!(name => "The project has an account with this name already");
    }

    let account = create!(User {
        kind: UserKind::Service,
        name,
        project_id: Some(project.id)
    })
    .await?;
    tracing::info!(project = project.slug, user = %account.id, "service account created");

    Ok(account)
}

/// Runs keep who started them, so the account is switched off and loses its tokens and roles.
pub async fn delete_service_account(mut account: User) -> laravel::Result<()> {
    if account.built_in {
        return Err(Problem::new("built_in_account", "Triggers need this account").into());
    }

    db::transaction(async |_| {
        account.tokens().delete().await?;
        RoleBinding::query()
            .filter(RoleBinding::user_id.eq(Some(account.id)))
            .delete()
            .await?;

        update!(account { active: false }).await
    })
    .await?;
    tracing::info!(user = %account.id, "service account deleted");

    Ok(())
}
