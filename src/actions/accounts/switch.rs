use laravel::db;
use laravel::model::update;

use crate::actions::access::keep_administrator;
use crate::models::User;

/// Switches an account off. Its sessions and tokens end at once, and stay ended when it is switched on again.
pub async fn deactivate(user: &mut User) -> laravel::Result<()> {
    keep_administrator(async || {
        user.tokens().delete().await?;
        db::table("sessions")
            .filter(db::col("user_id").eq(user.id))
            .delete()
            .await?;

        update!(user { active: false }).await
    })
    .await?;
    tracing::info!(user = %user.id, "user deactivated");

    Ok(())
}

/// Lets somebody in again, with the roles from before.
pub async fn activate(user: &mut User) -> laravel::Result<()> {
    update!(user { active: true }).await?;
    tracing::info!(user = %user.id, "user activated");

    Ok(())
}
