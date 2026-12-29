use app::models::{AuditEntry, User, UserKind};
use app::seeders;
use laravel::model::create;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;

use crate::support::contract::Fits;

const PASSWORD: &str = "correct-horse-battery";

/// An installation without an identity provider.
fn with_passwords() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_PASSWORD_SIGN_IN", "true")
        .create()
}

/// Next to a provider, passwords can stay for the accounts that are there.
fn with_provider() -> Application {
    app::testing::configure()
        .with_envs([
            ("DATENSTRECKE_PASSWORD_SIGN_IN", "true"),
            ("GOOGLE_CLIENT_ID", "id"),
            ("GOOGLE_CLIENT_SECRET", "secret"),
        ])
        .create()
}

async fn pat() -> laravel::Result<User> {
    create!(User::factory() { email: Some("pat@example.com"), password: PASSWORD }).await
}

async fn sign_in(app: &Application, email: &str, password: &str) -> TestResponse {
    app.post("/api/v1/session")
        .json(json!({ "email": email, "password": password }))
        .await
}

async fn sign_up(app: &Application, email: &str, password: &str) -> TestResponse {
    app.post("/api/v1/accounts")
        .json(json!({ "name": "Pat Doe", "email": email, "password": password }))
        .await
}

#[laravel::test(app = with_passwords)]
async fn a_person_signs_in_and_out(app: Application) -> laravel::Result<()> {
    let pat = pat().await?;
    let there = sign_in(&app, "Pat@example.com", PASSWORD).await;
    there
        .assert_created()
        .assert_fits("session_create")
        .assert_json_path("user.id", pat.id.to_string())
        .assert_authenticated_as(&pat);

    let shown = app.get("/api/v1/session").with_cookies_from(&there).await;
    shown
        .assert_ok()
        .assert_fits("session_get")
        .assert_json_path("user.email", "pat@example.com");
    let entry = AuditEntry::query().first_or_fail().await?;
    assert_eq!(
        (entry.operation.as_str(), entry.principal.as_str()),
        ("sign_in", "pat@example.com")
    );

    let gone = app.delete("/api/v1/session").with_cookies_from(&shown).await;
    gone.assert_no_content().assert_guest();
    app.get("/api/v1/session")
        .with_cookies_from(&gone)
        .await
        .assert_fits("session_get")
        .assert_json_path("user", json!(null));

    Ok(())
}

#[laravel::test(app = with_passwords)]
async fn a_refused_sign_in_does_not_tell_why(app: Application) -> laravel::Result<()> {
    pat().await?;
    create!(User::factory() { email: Some("gone@example.com"), password: PASSWORD, active: false }).await?;
    create!(User::factory() { email: Some("provider@example.com"), password: None::<laravel::hash::PasswordHash> })
        .await?;
    create!(User::factory() { email: Some("ci@example.com"), password: PASSWORD, kind: UserKind::Service }).await?;
    let refused = [
        ("pat@example.com", "wrong"),
        ("nobody@example.com", PASSWORD),
        ("gone@example.com", PASSWORD),
        ("provider@example.com", PASSWORD),
        ("ci@example.com", PASSWORD),
    ];

    for (email, password) in refused {
        sign_in(&app, email, password)
            .await
            .assert_unprocessable()
            .assert_exact_json(json!({
                "code": "wrong_credentials",
                "message": "The e-mail address or the password is wrong",
                "details": []
            }))
            .assert_guest();
    }

    Ok(())
}

#[laravel::test]
async fn passwords_can_be_switched_off(app: Application) -> laravel::Result<()> {
    pat().await?;
    sign_in(&app, "pat@example.com", PASSWORD)
        .await
        .assert_unprocessable()
        .assert_json_path("code", "password_disabled");
    sign_up(&app, "new@example.com", PASSWORD)
        .await
        .assert_json_path("code", "sign_up_closed");
    app.get("/api/v1/session").await.assert_json(json!({
        "user": null, "password_sign_in": false, "sign_up": false, "providers": []
    }));

    Ok(())
}

#[laravel::test(app = with_passwords)]
async fn guesses_are_limited(app: Application) -> laravel::Result<()> {
    pat().await?;

    for _ in 0..5 {
        sign_in(&app, "pat@example.com", "wrong").await.assert_unprocessable();
    }

    // Also with the right password, and for this account only.
    sign_in(&app, "pat@example.com", PASSWORD)
        .await
        .assert_too_many_requests()
        .assert_json_path("code", "throttled");
    sign_in(&app, "somebody@example.com", "wrong")
        .await
        .assert_unprocessable();

    Ok(())
}

#[laravel::test(app = with_passwords)]
async fn attempts_from_one_address_are_limited(app: Application) {
    for number in 0..100 {
        sign_in(&app, &format!("{number}@example.com"), "wrong")
            .await
            .assert_unprocessable();
    }

    sign_up(&app, "pat@example.com", PASSWORD)
        .await
        .assert_too_many_requests();
    // Behind the proxy, every person has an address of their own.
    app.post("/api/v1/session")
        .header("x-forwarded-for", "203.0.113.7")
        .json(json!({ "email": "pat@example.com", "password": "wrong" }))
        .await
        .assert_unprocessable();
}

#[laravel::test(app = with_passwords)]
async fn a_new_account_can_do_nothing(app: Application) -> laravel::Result<()> {
    let there = sign_up(&app, "Pat@example.com", PASSWORD).await;
    there
        .assert_created()
        .assert_fits("account_create")
        .assert_json_path("user.email", "pat@example.com")
        .assert_json_path("user.name", "Pat Doe");
    app.get("/api/v1/session")
        .with_cookies_from(&there)
        .await
        .assert_json(json!({ "user": { "name": "Pat Doe" }, "instance_scopes": [], "sign_up": true }));

    // An account that is there stays with its owner.
    sign_up(&app, "PAT@example.com", "another-long-password")
        .await
        .assert_invalid(&["email"]);
    sign_in(&app, "pat@example.com", PASSWORD).await.assert_created();

    for weak in ["short", "password1", "patdoe-pat@example.com"] {
        sign_up(&app, "patdoe-pat@example.com", weak)
            .await
            .assert_unprocessable()
            .assert_invalid(&["password"]);
    }

    Ok(())
}

#[laravel::test(app = with_provider)]
async fn a_provider_closes_the_sign_up(app: Application) {
    app.get("/api/v1/session")
        .await
        .assert_fits("session_get")
        .assert_json(json!({
            "password_sign_in": true,
            "sign_up": false,
            "providers": [{ "id": "google", "name": "Google", "url": "/auth/google/redirect" }]
        }));
    sign_up(&app, "pat@example.com", PASSWORD)
        .await
        .assert_json_path("code", "sign_up_closed");
}

#[laravel::test(app = with_passwords)]
async fn another_site_cannot_use_a_session(app: Application) -> laravel::Result<()> {
    app.seed(seeders::database).await;
    pat().await?;
    let there = sign_in(&app, "pat@example.com", PASSWORD).await;
    let ask = |site: &'static str| {
        app.post("/api/v1/tokens")
            .with_cookies_from(&there)
            .header("sec-fetch-site", site)
            .json(json!({}))
    };

    ask("cross-site").await.assert_unauthorized();
    ask("same-site").await.assert_forbidden();
    // The page of the Studio itself gets as far as the body.
    ask("same-origin").await.assert_unprocessable();
    app.post("/api/v1/session")
        .header("sec-fetch-site", "cross-site")
        .json(json!({ "email": "pat@example.com", "password": PASSWORD }))
        .await
        .assert_forbidden();

    Ok(())
}

/// Without HTTPS, a browser does not say where a request comes from, and the Studio sends the token instead.
#[laravel::test(app = with_passwords)]
async fn the_studio_signs_in_without_https(app: Application) -> laravel::Result<()> {
    pat().await?;
    let first = app.get("/api/v1/session").await;
    let token = first
        .headers()
        .get_all("set-cookie")
        .iter()
        .filter_map(|cookie| cookie.to_str().ok()?.strip_prefix("XSRF-TOKEN=")?.split(';').next())
        .map(|value| value.replace("%3D", "="))
        .next()
        .expect("a token against forgery");
    let ask = || {
        app.post("/api/v1/session")
            .with_cookies_from(&first)
            .header("sec-fetch-site", "none")
            .header("content-type", "application/json")
            .body(json!({ "email": "pat@example.com", "password": PASSWORD }).to_string())
    };

    ask().await.assert_forbidden();
    ask().header("x-xsrf-token", &token).await.assert_created();

    Ok(())
}

/// Every address of the API answers with JSON, whatever the client says that it takes.
#[laravel::test(app = with_passwords)]
async fn errors_are_json_without_being_asked(app: Application) {
    let ask = |body: &'static str| {
        app.post("/api/v1/session")
            .header("content-type", "application/json")
            .header("accept", "*/*")
            .body(body)
    };

    ask(r#"{"email": "pat@example.com", "password": "wrong"}"#)
        .await
        .assert_unprocessable()
        .assert_json_path("code", "wrong_credentials");
    ask(r#"{"email": "pat"}"#)
        .await
        .assert_unprocessable()
        .assert_json_path("code", "invalid")
        .assert_invalid(&["email", "password"]);
    ask("{}")
        .header("sec-fetch-site", "none")
        .await
        .assert_forbidden()
        .assert_header("content-type", "application/json")
        .assert_json_path("code", "forbidden");
    app.delete("/api/v1/session")
        .header("accept", "*/*")
        .await
        .assert_unauthorized()
        .assert_json_path("code", "unauthenticated");
    app.get("/api/v1/session")
        .token("dst_unknown")
        .await
        .assert_unauthorized()
        .assert_json_path("code", "unauthenticated");
}

#[laravel::test(app = with_passwords)]
async fn an_account_that_is_switched_off_is_nobody(app: Application) -> laravel::Result<()> {
    let mut pat = pat().await?;
    let there = sign_in(&app, "pat@example.com", PASSWORD).await;
    app.get("/api/v1/tokens").with_cookies_from(&there).await.assert_ok();
    app::actions::accounts::deactivate(&mut pat).await?;

    app.get("/api/v1/session")
        .with_cookies_from(&there)
        .await
        .assert_json_path("user", json!(null));
    app.get("/api/v1/tokens")
        .with_cookies_from(&there)
        .await
        .assert_unauthorized();

    Ok(())
}

/// As the server keeps its sessions outside of the tests.
fn with_stored_sessions() -> Application {
    app::testing::configure()
        .with_envs([
            ("DATENSTRECKE_PASSWORD_SIGN_IN", "true"),
            ("SESSION_DRIVER", "database"),
        ])
        .create()
}

#[laravel::test(app = with_stored_sessions)]
async fn a_session_does_not_come_back(app: Application) -> laravel::Result<()> {
    let mut pat = pat().await?;
    let there = sign_in(&app, "pat@example.com", PASSWORD).await;
    app.get("/api/v1/tokens").with_cookies_from(&there).await.assert_ok();

    app::actions::accounts::deactivate(&mut pat).await?;
    app::actions::accounts::activate(&mut pat).await?;
    app.get("/api/v1/tokens")
        .with_cookies_from(&there)
        .await
        .assert_unauthorized();

    Ok(())
}

#[laravel::test]
async fn mlflow_shows_every_project(app: Application) -> laravel::Result<()> {
    let shop = crate::support::Shop::open().await?;
    // Everything in one project is not enough.
    app.get("/api/v1/gates/mlflow")
        .acting_as(&shop.owner)
        .await
        .assert_forbidden();
    app.get("/api/v1/gates/mlflow").await.assert_unauthorized();

    app.seed(seeders::database).await;
    let boss = User::factory().create().await?;
    app::actions::access::administrate(&boss).await?;
    app.get("/api/v1/gates/mlflow")
        .acting_as(&boss)
        .await
        .assert_ok()
        .assert_fits("gate_mlflow");

    Ok(())
}
