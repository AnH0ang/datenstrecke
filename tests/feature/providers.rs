//! Signing in through the routes of the providers. Only what a provider answers is made up.

use app::access::{Grants, Scope};
use app::models::{Group, Token, User};
use app::seeders;
use laravel::http::client::{self, HttpFake};
use laravel::model::create;
use laravel::testing::prelude::*;

use crate::support::Shop;

fn with_providers() -> laravel::foundation::ApplicationBuilder {
    app::testing::configure().with_envs([
        ("OIDC_SERVER_URL", "https://login.test"),
        ("OIDC_CLIENT_ID", "id"),
        ("OIDC_CLIENT_SECRET", "secret"),
        ("GOOGLE_CLIENT_ID", "id"),
        ("GOOGLE_CLIENT_SECRET", "secret"),
        ("GITHUB_CLIENT_ID", "id"),
        ("GITHUB_CLIENT_SECRET", "secret"),
        ("GITLAB_CLIENT_ID", "id"),
        ("GITLAB_CLIENT_SECRET", "secret"),
        ("DATENSTRECKE_ADMIN_EMAIL", "Boss@example.com"),
    ])
}

fn application() -> Application {
    with_providers().create()
}

/// The operator vouches for the addresses of the company.
fn vouched() -> Application {
    with_providers()
        .with_envs([
            ("OIDC_SERVER_URL", "https://vouched.test"),
            ("OIDC_EMAIL_VERIFIED", "true"),
        ])
        .create()
}

fn broken() -> Application {
    with_providers()
        .with_env("OIDC_SERVER_URL", "https://broken.test")
        .create()
}

/// What a provider says about somebody.
#[derive(Clone, Copy)]
struct Claims {
    provider: &'static str,
    email: &'static str,
    verified: bool,
    groups: &'static [&'static str],
}

const PAT: Claims = Claims {
    provider: "oidc",
    email: "Pat@example.com",
    verified: true,
    groups: &[],
};

fn web(claims: Claims) -> HttpFake {
    let person = json!({
        "sub": "1", "name": "Pat Doe", "email": claims.email, "email_verified": claims.verified, "groups": claims.groups
    });

    client::fake()
        .with(
            "*/.well-known/openid-configuration",
            json!({
                "authorization_endpoint": "https://login.test/authorize",
                "token_endpoint": "https://login.test/token",
                "userinfo_endpoint": "https://login.test/userinfo"
            }),
        )
        .with("api.github.com/user/emails", {
            json!([{ "email": claims.email, "primary": true, "verified": claims.verified }])
        })
        .with(
            "api.github.com/user",
            json!({ "id": 1, "login": "pat", "name": "Pat Doe", "email": null }),
        )
        .with("github.com/login/oauth/access_token", json!({ "access_token": "z" }))
        .with("*/token", json!({ "access_token": "z" }))
        .with("*/userinfo", person)
}

/// Goes to a provider and comes back. Answers with the browser and the address where it ends.
async fn come(app: &Application, claims: Claims) -> (laravel::testing::TestResponse, String) {
    let _web = web(claims);

    walk(app, claims.provider, "code=c").await
}

async fn walk(app: &Application, provider: &str, answer: &str) -> (laravel::testing::TestResponse, String) {
    let there = app.get(format!("/auth/{provider}/redirect?next=/inbox")).await;
    there.assert_redirect();
    let address = there.header("location").unwrap().to_owned();
    let state = address
        .split(['?', '&'])
        .find_map(|part| part.strip_prefix("state="))
        .unwrap_or_default();
    let back = app
        .get(format!("/auth/{provider}/callback?{answer}&state={state}"))
        .with_cookies_from(&there)
        .await;
    back.assert_redirect();
    let end = back.header("location").unwrap().replace("http://localhost", "");

    (back, end)
}

async fn known(email: &str) -> laravel::Result<User> {
    User::first_where(User::email.eq(Some(email.to_owned())))
        .await?
        .or_abort(404)
}

async fn groups(user: &User) -> laravel::Result<Vec<String>> {
    user.groups().query().order_by(Group::name).pluck(Group::name).await
}

async fn administers(user: &User) -> laravel::Result<bool> {
    Ok(Grants::of(user).await?.allow(Scope::InstanceAdmin, "", ""))
}

const REFUSED: &str = "/sign-in?refused=true";

#[laravel::test(app = application)]
async fn the_providers_are_the_buttons_of_the_sign_in_page(app: Application) {
    app.get("/api/v1/session").await.assert_json(json!({ "providers": [
        { "id": "oidc", "name": "Single sign-on", "url": "/auth/oidc/redirect" },
        { "id": "google", "name": "Google", "url": "/auth/google/redirect" },
        { "id": "gitlab", "name": "GitLab", "url": "/auth/gitlab/redirect" },
        { "id": "github", "name": "GitHub", "url": "/auth/github/redirect" },
    ] }));
}

#[laravel::test(app = application)]
async fn somebody_new_gets_an_account_without_access(app: Application) -> laravel::Result<()> {
    for provider in ["oidc", "gitlab", "github"] {
        let (browser, end) = come(&app, Claims { provider, ..PAT }).await;
        assert_eq!(end, "/inbox", "{provider}");
        app.get("/api/v1/session")
            .with_cookies_from(&browser)
            .await
            .assert_json(json!({
                "user": { "email": "pat@example.com", "name": "Pat Doe" }, "instance_scopes": []
            }));
    }

    // The same address is the same person at every provider.
    assert_eq!(User::query().count().await?, 1);

    Ok(())
}

#[laravel::test(app = application)]
async fn a_verified_address_opens_the_account_that_was_added(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let added = create!(User::factory() { email: Some("pat@example.com"), password: "of-somebody-else" }).await?;
    shop.admit(&added).await?;
    let (browser, _) = come(&app, PAT).await;

    app.get(shop.url("/scopes"))
        .with_cookies_from(&browser)
        .await
        .assert_json_path_where("prod", |scopes: Vec<String>| scopes.len() > 20);
    // Whoever chose the password has never shown that the address is theirs.
    assert!(known("pat@example.com").await?.password.is_none());

    Ok(())
}

#[laravel::test(app = application)]
async fn an_address_that_nobody_has_checked_opens_nothing(app: Application) -> laravel::Result<()> {
    for provider in ["gitlab", "github"] {
        let claims = Claims {
            provider,
            verified: false,
            ..PAT
        };
        assert_eq!(come(&app, claims).await.1, REFUSED, "{provider}");
    }
    assert_eq!(User::query().count().await?, 0);

    // The company can make an account, but it cannot open one that is there.
    create!(User::factory() { email: Some("pat@example.com") }).await?;
    let claims = Claims { verified: false, ..PAT };
    assert_eq!(come(&app, claims).await.1, REFUSED);
    let claims = Claims {
        email: "new@example.com",
        ..claims
    };
    assert_eq!(come(&app, claims).await.1, "/inbox");

    Ok(())
}

#[laravel::test(app = application)]
async fn an_account_that_is_switched_off_stays_off(app: Application) -> laravel::Result<()> {
    come(&app, PAT).await;
    app::actions::accounts::deactivate(&mut known("pat@example.com").await?).await?;
    let (browser, end) = come(&app, PAT).await;

    assert_eq!(end, REFUSED);
    browser.assert_guest();

    Ok(())
}

#[laravel::test(app = application)]
async fn groups_come_from_the_provider_of_the_company_only(app: Application) -> laravel::Result<()> {
    come(
        &app,
        Claims {
            provider: "gitlab",
            groups: &["ops"],
            ..PAT
        },
    )
    .await;
    let pat = known("pat@example.com").await?;
    assert_eq!(groups(&pat).await?, [] as [std::string::String; 0]);

    come(
        &app,
        Claims {
            groups: &["ml", "ops"],
            ..PAT
        },
    )
    .await;
    assert_eq!(groups(&pat).await?, ["ml", "ops"]);
    come(&app, Claims { groups: &["ml"], ..PAT }).await;
    assert_eq!(groups(&pat).await?, ["ml"]);
    come(
        &app,
        Claims {
            provider: "gitlab",
            groups: &["ops"],
            ..PAT
        },
    )
    .await;
    assert_eq!(groups(&pat).await?, ["ml"]);

    Ok(())
}

#[laravel::test(app = application)]
async fn only_a_verified_address_makes_the_administrator(app: Application) -> laravel::Result<()> {
    app.seed(seeders::database).await;
    let boss = Claims {
        email: "boss@example.com",
        verified: false,
        ..PAT
    };
    assert_eq!(come(&app, boss).await.1, "/inbox");
    assert!(!administers(&known("boss@example.com").await?).await?);

    come(&app, Claims { verified: true, ..boss }).await;
    assert!(administers(&known("boss@example.com").await?).await?);

    Ok(())
}

#[laravel::test(app = vouched)]
async fn the_operator_can_vouch_for_the_company_only(app: Application) -> laravel::Result<()> {
    app.seed(seeders::database).await;
    let boss = Claims {
        email: "boss@example.com",
        verified: false,
        ..PAT
    };
    assert_eq!(
        come(
            &app,
            Claims {
                provider: "gitlab",
                ..boss
            }
        )
        .await
        .1,
        REFUSED
    );
    come(&app, boss).await;
    assert!(administers(&known("boss@example.com").await?).await?);

    Ok(())
}

#[laravel::test(app = application)]
async fn whoever_turns_back_ends_at_the_sign_in(app: Application) {
    let _web = web(PAT);

    assert_eq!(walk(&app, "oidc", "error=access_denied").await.1, REFUSED);
    assert_eq!(walk(&app, "github", "error=server_error").await.1, REFUSED);
    // An answer that nobody has asked for.
    app.get("/auth/oidc/callback?code=c&state=made-up")
        .await
        .assert_redirect_to(REFUSED);
}

#[laravel::test(app = broken)]
async fn a_provider_that_does_not_answer_ends_at_the_sign_in(app: Application) {
    let _web = client::fake().with("*", 500);

    app.get("/auth/oidc/redirect").await.assert_redirect_to(REFUSED);
    assert_eq!(walk(&app, "github", "code=c").await.1, REFUSED);
}

#[laravel::test]
async fn a_provider_without_keys_has_no_address(app: Application) {
    for provider in ["oidc", "google", "github", "microsoft", "elsewhere"] {
        for step in ["redirect", "callback"] {
            app.get(format!("/auth/{provider}/{step}")).await.assert_not_found();
        }
    }
}

#[laravel::test(app = application)]
async fn a_sign_in_does_not_lead_to_another_site(app: Application) {
    let _web = web(PAT);
    let there = app.get("/auth/github/redirect?next=//evil.test").await;
    let address = there.header("location").unwrap().to_owned();
    let (_, state) = address.split_once("&state=").unwrap();
    app.get(format!(
        "/auth/github/callback?code=c&state={}",
        state.split('&').next().unwrap()
    ))
    .with_cookies_from(&there)
    .await
    .assert_redirect_to("/");
}

/// A token is not a session, and it stays when its owner comes back in another way.
#[laravel::test(app = application)]
async fn tokens_stay_when_a_provider_is_linked(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let added = create!(User::factory() { email: Some("pat@example.com") }).await?;
    shop.admit(&added).await?;
    crate::tokens::issue(&shop, &added, &["flow:read"]).await?;
    come(&app, PAT).await;
    assert_eq!(Token::query().filter(Token::user_id.eq(added.id)).count().await?, 1);

    Ok(())
}
