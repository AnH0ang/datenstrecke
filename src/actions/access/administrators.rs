use laravel::db;

use super::{Principal, bind};
use crate::access::Environments;
use crate::models::{Role, RoleBinding, User};
use crate::support::Problem;

/// Makes somebody an administrator of the instance.
pub async fn administrate(user: &User) -> laravel::Result<RoleBinding> {
    let role = Role::first_where(Role::name.eq(Role::ADMINISTRATOR))
        .await?
        .ok_or_else(|| Problem::new("no_roles", "The preset roles are missing. Run `setup` first"))?;

    bind(&role, &Principal::User(user.clone()), None, Environments::All).await
}

/// Does something that can take the last administrator away from the instance, and undoes it when it has.
pub async fn keep_administrator<T>(work: impl AsyncFnOnce() -> laravel::Result<T>) -> laravel::Result<T> {
    db::transaction(async |_| {
        // Two at the same time would each rely on the administrator that the other one takes away...
        Role::query()
            .filter(Role::name.eq(Role::ADMINISTRATOR))
            .lock_for_no_key_update()
            .get()
            .await?;
        let before = administrated().await?;
        let done = work().await?;

        if before && !administrated().await? {
            return Err(Problem::new("last_admin", "This is the last instance administrator").into());
        }

        Ok(done)
    })
    .await
}

/// Whether anybody who can sign in administers the instance.
async fn administrated() -> laravel::Result<bool> {
    let held = db::query!(
        "SELECT DISTINCT roles.scopes FROM roles
         JOIN role_bindings ON role_bindings.role_id = roles.id AND role_bindings.project_id IS NULL
         LEFT JOIN group_user ON group_user.group_id = role_bindings.group_id
         JOIN users ON users.id = coalesce(role_bindings.user_id, group_user.user_id) AND users.active"
    )
    .select_as::<Held>()
    .await?;

    Ok(held.iter().any(|role| {
        role.scopes
            .iter()
            .any(|pattern| crate::access::Scope::InstanceAdmin.is_covered_by(pattern))
    }))
}

#[derive(db::FromRow)]
struct Held {
    #[db(json)]
    scopes: Vec<String>,
}
