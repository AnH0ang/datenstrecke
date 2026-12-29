use laravel::hash::{self, Password};
use laravel::model::{create, update};

use super::access::administrate;
use super::accounts::NewPerson;
use crate::access::PRESETS;
use crate::config::{Administrator, SignIn};
use crate::models::{Pool, Role, User};

/// What every installation needs, as this version defines it. Running it again brings an older one up to date.
pub async fn setup() -> laravel::Result<()> {
    for preset in PRESETS {
        Role::update_or_create(
            Role::name.eq(preset.name),
            create!(Role {
                description: preset.description,
                scopes: preset.scopes(),
                preset: true,
                ..
            }),
        )
        .await?;
    }

    for (name, description) in Pool::BUILT_IN {
        Pool::first_or_create(Pool::name.eq(name), create!(Pool { description, .. })).await?;
    }

    let config = laravel::config();
    let administrator = config.section::<Administrator>();

    if config.section::<SignIn>().password && !administrator.email.is_empty() && !administrator.password.is_empty() {
        first_administrator(administrator).await?;
    }

    Ok(())
}

/// The administrator that the operator configured. The configured password wins over any other.
async fn first_administrator(administrator: &Administrator) -> laravel::Result<()> {
    let password = Password::from(administrator.password.as_str());
    let address = administrator.email.to_lowercase();
    let mut user = match User::first_where(User::email.eq(Some(address))).await? {
        Some(user) => user,
        None => NewPerson::at(&administrator.email).create().await?,
    };
    let chosen = match &user.password {
        Some(chosen) => hash::check(&password, chosen).await,
        None => false,
    };

    if !chosen {
        // Somebody else may have signed up with the address. This ends their sessions as well...
        update!(user { password: &password }).await?;
    }

    administrate(&user).await?;

    Ok(())
}
