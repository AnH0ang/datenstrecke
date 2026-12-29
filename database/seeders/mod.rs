use laravel::db::seeder;

use crate::actions;

/// What every installation needs, the same as the command `setup` writes.
#[seeder(default, without_events)]
pub async fn database() -> laravel::Result<()> {
    actions::setup().await
}
