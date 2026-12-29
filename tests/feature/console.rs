use app::access::{Grants, Scope};
use app::models::{Group, Pool, Role, RoleBinding, User};
use laravel::hash;
use laravel::testing::prelude::*;

use crate::support::Shop;

fn with_administrator() -> Application {
    app::testing::configure()
        .with_envs([
            ("DATENSTRECKE_PASSWORD_SIGN_IN", "true"),
            ("DATENSTRECKE_ADMIN_EMAIL", "Boss@example.com"),
            ("DATENSTRECKE_ADMIN_PASSWORD", "of-the-operator"),
        ])
        .create()
}

async fn person(email: &str) -> laravel::Result<User> {
    User::at(email).await
}

async fn allows(user: &User, scope: Scope, project: &str) -> laravel::Result<bool> {
    Ok(Grants::of(user).await?.allow(scope, project, ""))
}

#[laravel::test(app = with_administrator)]
async fn setup_can_be_repeated(app: Application) -> laravel::Result<()> {
    app.command("setup").await.assert_successful();
    let boss = person("boss@example.com").await?;
    assert!(allows(&boss, Scope::InstanceAdmin, "").await?);
    assert!(hash::check("of-the-operator", boss.password.as_ref().unwrap()).await);

    app.command("setup").await.assert_successful();
    assert_eq!(person("boss@example.com").await?.password, boss.password);
    assert_eq!(RoleBinding::query().count().await?, 1);
    assert_eq!((Role::query().count().await?, Pool::query().count().await?), (8, 1));

    Ok(())
}

#[laravel::test(app = with_administrator)]
async fn the_configured_password_wins(app: Application) -> laravel::Result<()> {
    // Somebody was faster than the operator, and gets nothing for it.
    app.post("/api/v1/accounts")
        .json(json!({ "name": "Early", "email": "boss@example.com", "password": "of-somebody-else" }))
        .await
        .assert_created();
    assert!(!allows(&person("boss@example.com").await?, Scope::InstanceAdmin, "").await?);
    app.command("setup").await.assert_successful();
    let boss = person("boss@example.com").await?;
    assert!(hash::check("of-the-operator", boss.password.as_ref().unwrap()).await);

    Ok(())
}

#[laravel::test]
async fn without_a_configured_administrator_there_is_none(app: Application) -> laravel::Result<()> {
    app.command("setup").await.assert_successful();
    assert_eq!(User::query().count().await?, 0);

    Ok(())
}

const ASKED: &str = "Password (empty for somebody who comes from an identity provider)";

#[laravel::test]
async fn accounts_are_made_and_switched_off(app: Application) -> laravel::Result<()> {
    app.command("setup").await.assert_successful();
    app.command("user:create Pat@example.com --name 'Pat Doe'")
        .expects_password(ASKED, "correct-horse-battery")
        .await
        .assert_successful();
    app.command("user:create other@example.com")
        .expects_password(ASKED, "")
        .await
        .assert_successful();
    app.command("user:create pat@example.com")
        .expects_password(ASKED, "")
        .await
        .assert_failed();
    app.command("user:create weak@example.com")
        .expects_password(ASKED, "password")
        .await
        .assert_failed();
    app.command("user:list")
        .await
        .assert_successful()
        .assert_output_contains("pat@example.com")
        .assert_output_contains("Pat Doe");
    assert!(person("other@example.com").await?.password.is_none());

    app.command("user:password other@example.com")
        .expects_password("New password", "correct-horse-battery")
        .await
        .assert_successful();
    assert!(person("other@example.com").await?.password.is_some());

    app.command("user:deactivate pat@example.com").await.assert_successful();
    assert!(!person("pat@example.com").await?.active);
    app.command("user:activate pat@example.com").await.assert_successful();
    assert!(person("pat@example.com").await?.active);
    app.command("user:deactivate nobody@example.com")
        .await
        .assert_failed()
        .assert_error_output_contains("No account with the address nobody@example.com");

    Ok(())
}

#[laravel::test]
async fn groups_and_roles_are_given_on_the_server(app: Application) -> laravel::Result<()> {
    app.command("setup").await.assert_successful();
    let shop = Shop::open().await?;
    let pat = User::factory().create().await?;
    let (address, slug) = (pat.address(), shop.project.slug.as_str());

    app.command("group:create ml").await.assert_successful();
    app.command(&format!("group:add ml {address}"))
        .await
        .assert_successful();
    app.command("group:list")
        .await
        .assert_output_contains("ml")
        .assert_output_contains(address);
    app.command(&format!(
        "role:grant operator ml --group --project {slug} --environments prod"
    ))
    .await
    .assert_successful();
    let grants = Grants::of(&pat).await?;
    assert!(grants.allow(Scope::RunApprove, slug, "prod") && !grants.allow(Scope::RunApprove, slug, "work"));
    app.command(&format!("group:remove ml {address}"))
        .await
        .assert_successful();
    assert!(!allows(&pat, Scope::RunApprove, slug).await?);
    app.command(&format!(
        "role:revoke operator ml --group --project {slug} --environments prod"
    ))
    .await
    .assert_successful();
    app.command(&format!("role:revoke operator ml --group --project {slug}"))
        .await
        .assert_failed();
    app.command("group:delete ml").await.assert_successful();
    assert_eq!(Group::query().count().await?, 0);

    app.command(&format!("role:grant instance-admin {address}"))
        .await
        .assert_successful();
    assert!(allows(&pat, Scope::InstanceAdmin, "").await?);

    for wrong in [
        format!("role:grant trigger {address}"),
        format!("role:grant nothing {address}"),
        format!("role:grant instance-admin {address} --project {slug}"),
        format!("role:grant viewer {address} --environments test"),
        "role:grant viewer nobody@example.com".to_owned(),
    ] {
        app.command(&wrong).await.assert_failed();
    }

    Ok(())
}

#[laravel::test]
async fn the_last_administrator_stays_on_the_server_too(app: Application) -> laravel::Result<()> {
    app.command("setup").await.assert_successful();
    let pat = User::factory().create().await?;
    let address = pat.address();
    app.command("group:create admins").await;
    app.command(&format!("group:add admins {address}")).await;
    app.command("role:grant instance-admin admins --group")
        .await
        .assert_successful();

    for way in [
        format!("user:deactivate {address}"),
        format!("group:remove admins {address}"),
        "group:delete admins".to_owned(),
        "role:revoke instance-admin admins --group".to_owned(),
    ] {
        app.command(&way)
            .await
            .assert_failed()
            .assert_error_output_contains("This is the last instance administrator");
    }

    assert!(allows(&pat, Scope::InstanceAdmin, "").await?);

    Ok(())
}
