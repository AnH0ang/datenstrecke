use laravel::model::create;

use crate::models::Pool;
use crate::support::Problem;

/// Adds a pool, or changes the description of one. The workers that serve it are started separately.
pub async fn describe(name: &str, description: &str) -> laravel::Result<Pool> {
    Pool::update_or_create(Pool::name.eq(name), create!(Pool { description, .. })).await
}

/// Takes a pool off the list, which stops none of its workers.
pub async fn delete(pool: Pool) -> laravel::Result<()> {
    if pool.is_built_in() {
        return Err(Problem::new("built_in_pool", "Every installation needs this pool").into());
    }

    pool.delete().await?;

    Ok(())
}
