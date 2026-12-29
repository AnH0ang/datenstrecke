use laravel::console::{Console, command};

use crate::actions;

/// Write the preset roles, the built-in pools and the first administrator. Every start of the server does this.
#[command("setup")]
pub async fn setup(console: &mut Console) -> laravel::Result<()> {
    actions::setup().await?;
    console.success("Roles and pools are ready.");

    Ok(())
}
