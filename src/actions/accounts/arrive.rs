use laravel::auth::social::User as Profile;
use laravel::db;
use laravel::model::{create, update};
use serde_json::Value;

use super::NewPerson;
use crate::actions::access::administrate;
use crate::config::{Administrator, SignIn};
use crate::models::{Group, SocialAccount, User, UserKind};
use crate::services::identity::COMPANY;

/// The account of somebody who comes from a provider, with what the provider says about them.
///
/// Nobody is let in whose address the provider has not verified, because anybody could claim to have it. The provider
/// of the company is asked first, so it can make an account, but it cannot open one that was there before either.
pub async fn arrive(
    profile: &Profile,
    sign_in: &SignIn,
    administrator: &Administrator,
) -> laravel::Result<Option<User>> {
    let user = db::transaction(async |_| {
        let Some(user) = account_of(profile).await?.filter(|user| user.active) else {
            return Ok(None);
        };

        // Anybody can make a group with any name at a public provider, and GitLab sends them along...
        if profile.provider == COMPANY
            && let Some(groups) = profile.raw[&sign_in.oidc_group_claim].as_array()
        {
            join(&user, groups).await?;
        }

        if !administrator.email.is_empty()
            && profile
                .verified_email()
                .is_some_and(|address| address.eq_ignore_ascii_case(&administrator.email))
        {
            administrate(&user).await?;
        }

        Ok(Some(user))
    })
    .await?;

    if user.is_none() {
        tracing::warn!(provider = profile.provider.as_str(), "sign-in refused");
    }

    Ok(user)
}

async fn account_of(profile: &Profile) -> laravel::Result<Option<User>> {
    let known = SocialAccount::query()
        .filter(SocialAccount::provider.eq(&profile.provider) & SocialAccount::provider_id.eq(&profile.id))
        .with(SocialAccount::user)
        .first()
        .await?;

    if let Some(known) = known {
        return Ok(Some(User::clone(&known.user)));
    }

    let verified = profile.verified_email().map(str::to_lowercase);
    let address = profile.email.as_ref().map(|email| email.address.to_lowercase());
    let there = match &address {
        Some(address) => User::first_where(User::email.eq(Some(address.clone()))).await?,
        None => None,
    };
    let user = match there {
        Some(mut user) if verified.is_some() => {
            // Whoever chose the password has never shown that the address is theirs...
            if user.password.is_some() {
                update!(user { password: None }).await?;
            }

            user
        }
        None if verified.is_some() || profile.provider == COMPANY => newcomer(profile, address).await?,
        _ => return Ok(None),
    };
    create!(SocialAccount {
        user_id: user.id,
        provider: &profile.provider,
        provider_id: &profile.id
    })
    .await?;

    Ok(Some(user))
}

async fn newcomer(profile: &Profile, address: Option<String>) -> laravel::Result<User> {
    let name = profile.name.as_ref().or(profile.nickname.as_ref());
    let short = |name: &String| name.chars().take(150).collect::<String>();

    let Some(address) = address else {
        // Nothing else tells people without an address apart...
        let name = short(name.unwrap_or(&profile.id));

        return create!(User {
            kind: UserKind::Person,
            name
        })
        .await;
    };
    let person = NewPerson {
        name: name.map_or_else(String::new, short),
        ..NewPerson::at(&address)
    };

    person.create().await
}

/// The groups of a person are the ones of the company, at each sign-in.
async fn join(user: &User, claimed: &[Value]) -> laravel::Result<()> {
    let mut groups = Vec::new();

    for name in claimed {
        let name = name.as_str().map_or_else(|| name.to_string(), str::to_owned);

        if name.is_empty() || name.chars().count() > Group::LONGEST {
            tracing::warn!(user = %user.id, "a group with a name that does not fit was left out");
            continue;
        }

        groups.push(Group::named(&name).await?.id);
    }

    let changes = user.groups().sync(&groups).await?;

    if !changes.attached.is_empty() || !changes.detached.is_empty() {
        tracing::info!(user = %user.id, joined = ?changes.attached, left = ?changes.detached, "groups changed");
    }

    Ok(())
}
