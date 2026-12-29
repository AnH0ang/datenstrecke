use app::access::{Environments, Grants};
use app::actions::accounts::{self, NewToken};
use app::models::{Token, User, UserKind};
use laravel::model::update;
use laravel::testing::prelude::*;

use crate::support::Shop;
use crate::support::contract::Fits;

/// A token of somebody, and its secret.
pub async fn issue(shop: &Shop, owner: &User, scopes: &[&str]) -> laravel::Result<(Token, String)> {
    let wanted = NewToken {
        name: "ci".to_owned(),
        scopes: scopes.iter().map(|scope| (*scope).to_owned()).collect(),
        days: 5,
    };

    wanted.issue(owner, &shop.project, &Grants::of(owner).await?).await
}

#[laravel::test]
async fn a_person_makes_a_token_and_revokes_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let made = app
        .post("/api/v1/tokens")
        .acting_as(&shop.owner)
        .json(json!({ "name": "laptop", "scopes": ["flow:*", "run:read"], "project": shop.project.slug }))
        .await;
    made.assert_created()
        .assert_fits("token_create")
        .assert_json(json!({ "token": { "name": "laptop", "expired": false, "last_used_at": null } }));
    let answer = made.json();
    let secret = answer["secret"].as_str().unwrap().to_owned();
    let token = Token::query().first_or_fail().await?;
    assert!(secret.starts_with("dst_") && secret.starts_with(&token.prefix));
    assert_eq!(token.digest, Token::digest_of(&secret));
    assert!(token.expires_at > (laravel::now() + 89.days()).timestamp());

    // The secret is shown once, and works without a session and without protection against forgery.
    let listed = app.get("/api/v1/tokens").token(&secret).await;
    listed
        .assert_ok()
        .assert_fits("token_list")
        .assert_dont_see(&secret)
        .assert_dont_see(&token.digest);
    assert_eq!(listed.json()["tokens"][0]["project"], shop.project.slug.as_str());

    // Somebody else cannot touch it.
    let stranger = User::factory().create().await?;
    app.delete(format!("/api/v1/tokens/{}", token.id))
        .acting_as(&stranger)
        .await
        .assert_not_found();
    app.delete(format!("/api/v1/tokens/{}", token.id))
        .acting_as(&shop.owner)
        .await
        .assert_no_content();
    app.get("/api/v1/tokens")
        .token(&secret)
        .await
        .assert_unauthorized()
        .assert_header("www-authenticate", "Bearer error=\"invalid_token\"")
        .assert_json(json!({ "code": "unauthenticated", "message": "The token is unknown, expired or revoked" }));

    Ok(())
}

#[laravel::test]
async fn a_token_narrows_its_owner(app: Application) -> laravel::Result<()> {
    let (shop, other) = (Shop::open().await?, Shop::open().await?);
    other.admit(&shop.owner).await?;
    let (_, secret) = issue(&shop, &shop.owner, &["flow:read"]).await?;

    app.get(shop.url("/graph?env=prod")).token(&secret).await.assert_ok();
    app.get(shop.url("/members")).token(&secret).await.assert_forbidden();
    app.get(other.url("/graph?env=prod"))
        .token(&secret)
        .await
        .assert_forbidden();
    app.get(shop.url("/scopes"))
        .token(&secret)
        .await
        .assert_exact_json(json!({ "prod": ["flow:read"], "dev": ["flow:read"] }));

    Ok(())
}

#[laravel::test]
async fn a_token_makes_no_tokens(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let (_, secret) = issue(&shop, &shop.owner, &["*"]).await?;
    app.post("/api/v1/tokens")
        .token(&secret)
        .json(json!({ "name": "x", "scopes": ["flow:read"], "project": shop.project.slug }))
        .await
        .assert_unprocessable()
        .assert_json_path("code", "needs_session");

    Ok(())
}

#[laravel::test]
async fn a_token_hands_out_no_more_than_it_holds(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    app.seed(app::seeders::database).await;
    let role = app::models::Role::first_where(app::models::Role::name.eq("viewer"))
        .await?
        .expect("a preset");
    // The owner holds everything, but this key may only look after the members.
    let (_, secret) = issue(&shop, &shop.owner, &["member:write"]).await?;
    app.post(shop.url("/members"))
        .token(&secret)
        .json(json!({ "kind": "group", "principal": "ml", "role": role.id }))
        .await
        .assert_unprocessable()
        .assert_json_path("code", "grant_ceiling");

    Ok(())
}

#[laravel::test]
async fn nobody_makes_a_token_with_more_than_they_hold(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let person = User::factory().create().await?;
    let ask = async |scopes: &[&str]| {
        app.post("/api/v1/tokens")
            .acting_as(&person)
            .json(json!({ "name": "x", "scopes": scopes, "project": shop.project.slug }))
            .await
    };

    // Without a role, the project might as well not be there.
    ask(&["flow:read"]).await.assert_not_found();
    shop.grant(&person, &["flow:read", "run:read"], Environments::Dev)
        .await?;
    ask(&["flow:read", "run:read"]).await.assert_created();

    for (scope, message) in [
        ("flow:write", format!("{} does not hold flow:write here", person.name)),
        (
            "flow:run",
            format!("{} does not hold flow:run in any environment", person.name),
        ),
        ("flow:*", format!("{} does not hold flow:* here", person.name)),
        ("*", format!("{} does not hold * here", person.name)),
    ] {
        ask(&[scope])
            .await
            .assert_unprocessable()
            .assert_json(json!({ "code": "grant_ceiling", "message": message }));
    }
    ask(&["flow:fly"])
        .await
        .assert_json(json!({ "code": "unknown_scope", "message": "Unknown scope flow:fly" }));
    ask(&[]).await.assert_invalid(&["scopes"]);

    Ok(())
}

#[laravel::test]
async fn a_token_ends(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let ask = async |secret: &str| app.get("/api/v1/tokens").token(secret).await.status().as_u16();

    let (mut token, secret) = issue(&shop, &shop.owner, &["flow:read"]).await?;
    assert_eq!(ask(&secret).await, 200);
    token.refresh().await?;
    let used = token.last_used_at;
    assert!(used.is_some());
    assert_eq!(ask(&secret).await, 200);
    token.refresh().await?;
    // To the minute.
    assert_eq!(token.last_used_at, used);

    update!(token {
        expires_at: laravel::now() - 1.seconds()
    })
    .await?;
    assert_eq!(ask(&secret).await, 401);

    let (_, secret) = issue(&shop, &shop.owner, &["flow:read"]).await?;
    let mut owner = shop.owner.clone();
    accounts::deactivate(&mut owner).await?;
    accounts::activate(&mut owner).await?;
    assert_eq!(ask(&secret).await, 401);
    assert_eq!(ask("dst_unknown").await, 401);

    Ok(())
}

#[laravel::test]
async fn a_service_account_gets_a_token_and_loses_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let account = app
        .post(shop.url("/service-accounts"))
        .acting_as(&shop.owner)
        .json(json!({ "name": "ci" }))
        .await;
    account.assert_created().assert_fits("service_account_create");
    app.post(shop.url("/service-accounts"))
        .acting_as(&shop.owner)
        .json(json!({ "name": "ci" }))
        .await
        .assert_invalid(&["name"]);
    let account = User::query()
        .filter(User::kind.eq(UserKind::Service))
        .first_or_fail()
        .await?;
    let tokens = shop.url(&format!("/service-accounts/{}/tokens", account.id));
    let ask = |scope: &str| {
        app.post(&tokens)
            .acting_as(&shop.owner)
            .json(json!({ "name": "github", "scopes": [scope] }))
    };

    // It can do nothing until it is given a role.
    ask("flow:read").await.assert_json_path("code", "grant_ceiling");
    shop.grant(&account, &["flow:read"], Environments::All).await?;
    let made = ask("flow:read").await;
    made.assert_created().assert_fits("service_token_create");
    let answer = made.json();
    let secret = answer["secret"].as_str().unwrap();
    app.get(shop.url("/graph?env=prod")).token(secret).await.assert_ok();

    let listed = app.get(shop.url("/service-accounts")).acting_as(&shop.owner).await;
    listed
        .assert_ok()
        .assert_fits("service_account_list")
        .assert_json(json!({
            "accounts": [{ "name": "ci", "built_in": false }], "tokens": [{ "name": "github", "owner": "ci" }]
        }));

    let id = answer["token"]["id"].as_str().unwrap();
    app.delete(shop.url(&format!("/tokens/{id}")))
        .acting_as(&shop.owner)
        .await
        .assert_no_content();
    app.get(shop.url("/graph?env=prod"))
        .token(secret)
        .await
        .assert_unauthorized();

    Ok(())
}

#[laravel::test]
async fn nobody_borrows_scopes_from_a_service_account(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let account = accounts::create_service_account(&shop.project, "ci").await?;
    shop.grant(&account, &["run:read", "dataset:export"], Environments::All)
        .await?;
    let keeper = User::factory().create().await?;
    shop.grant(&keeper, &["token:write"], Environments::All).await?;
    shop.grant(&keeper, &["run:read"], Environments::Dev).await?;
    let ask = |scope: &str| {
        app.post(shop.url(&format!("/service-accounts/{}/tokens", account.id)))
            .acting_as(&keeper)
            .json(json!({ "name": "x", "scopes": [scope] }))
    };

    ask("dataset:export").await.assert_json(
        json!({ "code": "grant_ceiling", "message": "You do not hold dataset:export, so you cannot grant it" }),
    );
    // The account can also read the runs in `prod`, and the keeper cannot.
    ask("run:read").await.assert_json_path("code", "grant_ceiling");
    shop.grant(&keeper, &["run:read"], Environments::Prod).await?;
    ask("run:read").await.assert_created();

    Ok(())
}

#[laravel::test]
async fn a_service_account_loses_everything_but_its_row(app: Application) -> laravel::Result<()> {
    let (shop, other) = (Shop::open().await?, Shop::open().await?);
    let mut account = accounts::create_service_account(&shop.project, "Nightly CI").await?;
    shop.grant(&account, &["run:read"], Environments::All).await?;
    issue(&shop, &account, &["run:read"]).await?;
    let id = account.id;
    let address = |shop: &Shop| shop.url(&format!("/service-accounts/{id}"));

    // Another project does not know it.
    app.delete(address(&other))
        .acting_as(&other.owner)
        .await
        .assert_not_found();
    app.delete(address(&shop))
        .acting_as(&shop.owner)
        .await
        .assert_no_content();
    account.refresh().await?;
    assert!(!account.active);
    assert_eq!(account.tokens().count().await?, 0);
    accounts::activate(&mut account).await?;
    assert_eq!(
        Grants::of(&account).await?.effective(&shop.project.slug, ""),
        [] as [app::access::Scope; 0]
    );

    // Triggers run as this one.
    update!(account { built_in: true }).await?;
    app.delete(address(&shop))
        .acting_as(&shop.owner)
        .await
        .assert_unprocessable()
        .assert_json_path("code", "built_in_account");

    Ok(())
}
