use app::access::Environments;
use app::models::{LanguageModel, User};
use laravel::db;
use laravel::http::client;
use laravel::testing::prelude::*;
use serde_json::{Value, json};

use crate::support::Shop;
use crate::support::contract::Fits;
use crate::support::language_model::{ADDRESS, KEY, Local, calls, connected, says};

fn settings() -> Value {
    json!({ "type": "openai", "model": "gpt-large", "base_url": ADDRESS, "api_key": KEY })
}

fn with(changes: &Value) -> Value {
    let mut settings = settings();
    settings
        .as_object_mut()
        .unwrap()
        .extend(changes.as_object().unwrap().clone());
    settings
}

#[laravel::test]
async fn a_language_model_is_connected_listed_tested_and_deleted(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let made = app
        .put(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .json(with(&json!({ "headers": { "X-Team": "shop" } })))
        .await;
    made.assert_ok().assert_fits("language_model_set");
    made.assert_json(json!({
        "name": "gpt",
        "type": "openai",
        "config": { "model": "gpt-large", "base_url": ADDRESS },
        "secrets": ["api_key", "headers"],
        "sees_rows": false,
        "tested_at": null,
        "test_error": "",
    }));

    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "word_say", &json!({ "word": "datenstrecke" })))
            .push(says("Done")),
    );
    let tested = app
        .post(shop.url("/language-models/gpt/test"))
        .acting_as(&shop.owner)
        .await;
    tested.assert_ok().assert_fits("language_model_test");
    tested.assert_json(json!({ "ok": true, "error": "" }));
    http.assert_sent(|request| {
        request.url() == format!("{ADDRESS}/chat/completions")
            && request.has_header("authorization", &format!("Bearer {KEY}"))
            && request.has_header("x-team", "shop")
    });

    let listed = app.get(shop.url("/language-models")).acting_as(&shop.owner).await;
    listed.assert_ok().assert_fits("language_model_list");
    assert!(listed.json()["language_models"][0]["tested_at"].is_string());

    app.delete(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .await
        .assert_no_content()
        .assert_fits("language_model_delete");
    app.delete(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .await
        .assert_not_found();

    Ok(())
}

#[laravel::test]
async fn a_key_is_never_told_and_not_stored_as_text(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let made = app
        .put(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .json(settings())
        .await;
    let listed = app.get(shop.url("/language-models")).acting_as(&shop.owner).await;

    for response in [made, listed] {
        assert!(!String::from_utf8_lossy(response.bytes()).contains(KEY));
    }

    let id = shop.project.id;
    let stored: Option<String> = db::query!("SELECT secrets FROM language_models WHERE project_id = {id}")
        .scalar()
        .await?;
    assert!(!stored.unwrap().contains(KEY));

    Ok(())
}

#[laravel::test]
async fn a_key_stays_until_the_address_changes(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let put = async |settings: Value| {
        app.put(shop.url("/language-models/gpt"))
            .acting_as(&shop.owner)
            .json(settings)
            .await
            .assert_ok();
        let model = shop.project.language_model("gpt").await.unwrap();

        model.secrets.api_key.clone()
    };

    assert_eq!(put(settings()).await, KEY);
    assert_eq!(put(with(&json!({ "model": "gpt-small", "api_key": "" }))).await, KEY);
    // Otherwise whoever may change the address could have the key sent to a server of their own.
    let elsewhere = json!({ "base_url": "https://elsewhere.example.com", "api_key": "" });
    assert_eq!(put(with(&elsewhere)).await, "");

    Ok(())
}

#[laravel::test]
async fn what_is_wrong_is_named(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let put = async |name: &str, settings: Value| {
        app.put(shop.url(&format!("/language-models/{name}")))
            .acting_as(&shop.owner)
            .json(settings)
            .await
    };
    let cases = [
        (json!({ "base_url": "" }), "base_url: "),
        (json!({ "base_url": "models.example.com" }), "starts with https://"),
        (json!({ "base_url": "file:///etc/passwd" }), "starts with https://"),
        (
            json!({ "base_url": "http://169.254.169.254/latest" }),
            "does not allow models at 169.254.169.254",
        ),
        (
            json!({ "type": "anthropic", "base_url": "", "api_key": "" }),
            "api_key: ",
        ),
    ];

    for (changes, message) in cases {
        let refused = put("gpt", with(&changes)).await;
        refused.assert_unprocessable();
        assert_eq!(refused.json()["code"], "invalid_model");
        assert!(
            refused.json()["message"].as_str().unwrap().contains(message),
            "{message}"
        );
    }

    put("gpt", with(&json!({ "type": "llama" })))
        .await
        .assert_unprocessable();
    put("2nd.model", settings()).await.assert_unprocessable();
    assert_eq!(shop.project.language_models().count().await?, 0);

    Ok(())
}

fn only_ollama() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", "ollama, localhost")
        .create()
}

/// The Compose file passes the variable on, also when nobody has set it.
fn without_a_list() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", "")
        .create()
}

#[laravel::test(app = without_a_list)]
async fn an_empty_list_allows_every_host(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    app.put(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .json(settings())
        .await
        .assert_ok();

    Ok(())
}

#[laravel::test(app = only_ollama)]
async fn an_installation_can_limit_the_hosts(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let put = async |settings: Value| {
        app.put(shop.url("/language-models/gpt"))
            .acting_as(&shop.owner)
            .json(settings)
            .await
    };

    let refused = put(settings()).await;
    refused.assert_unprocessable();
    assert_eq!(
        refused.json()["message"],
        "This installation does not allow models at models.example.com"
    );
    put(with(&json!({ "base_url": "http://ollama:11434/v1" })))
        .await
        .assert_ok();

    Ok(())
}

#[laravel::test]
async fn a_model_without_tools_does_not_suit_the_assistant(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let model = connected(&shop.project, false).await?;
    let _http = client::fake().with("models.example.com/*", says("datenstrecke"));
    let tested = app
        .post(shop.url("/language-models/gpt/test"))
        .acting_as(&shop.owner)
        .await;
    assert_eq!(tested.json()["ok"], false);

    let model = LanguageModel::find_or_fail(model.id).await?;
    assert!(model.tested_at.is_some());
    assert!(model.test_error.contains("does not use tools"));

    Ok(())
}

#[laravel::test]
async fn an_error_does_not_repeat_the_key(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let refusal = json!({ "error": { "message": format!("Incorrect API key provided: {KEY}") } });
    let _http = client::fake().with("models.example.com/*", client::response().status(401).json(refusal));
    let tested = app
        .post(shop.url("/language-models/gpt/test"))
        .acting_as(&shop.owner)
        .await;
    tested.assert_ok().assert_fits("language_model_test");
    assert_eq!(
        tested.json()["error"],
        "The language model answered 401. The key is wrong. Incorrect API key provided: [redacted]"
    );

    Ok(())
}

/// Otherwise the key would go to a host that nobody has named, and the list of allowed hosts would mean nothing.
#[laravel::test]
async fn nobody_is_sent_to_another_host(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let local = Local::sends(|port| {
        format!("HTTP/1.1 307 Moved\r\nlocation: http://localhost:{port}/v1/other\r\ncontent-length: 0\r\n\r\n")
    })
    .await;
    app.put(shop.url("/language-models/gpt"))
        .acting_as(&shop.owner)
        .json(with(&json!({ "base_url": local.address })))
        .await
        .assert_ok();
    let tested = app
        .post(shop.url("/language-models/gpt/test"))
        .acting_as(&shop.owner)
        .await;

    assert_eq!(
        tested.json()["error"],
        "The language model answered 307. Temporary Redirect"
    );
    assert_eq!(local.seen.borrow().0, 1);

    Ok(())
}

#[laravel::test]
async fn anthropic_gets_its_own_api(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let changes = json!({ "type": "anthropic", "model": "claude-opus-5-6", "base_url": "https://api.anthropic.com" });
    app.put(shop.url("/language-models/claude"))
        .acting_as(&shop.owner)
        .json(with(&changes))
        .await
        .assert_ok();
    let overloaded = json!({ "type": "error", "error": { "type": "overloaded_error", "message": "Overloaded" } });
    let http = client::fake().with("api.anthropic.com/*", client::response().status(529).json(overloaded));
    let tested = app
        .post(shop.url("/language-models/claude/test"))
        .acting_as(&shop.owner)
        .await;

    assert_eq!(
        tested.json()["error"],
        "The language model has too much to do. Overloaded"
    );
    http.assert_sent(|request| {
        let body = request.data();

        request.url() == "https://api.anthropic.com/v1/messages"
            && request.has_header("x-api-key", KEY)
            && body["cache_control"] == json!({ "type": "ephemeral" })
            && body["max_tokens"] == 32_000
    });

    Ok(())
}

#[laravel::test]
async fn only_who_may_change_connections_changes_language_models(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let reader = User::factory().create().await?;
    shop.grant(&reader, &["connection:read"], Environments::All).await?;

    app.get(shop.url("/language-models"))
        .acting_as(&reader)
        .await
        .assert_ok();
    app.put(shop.url("/language-models/gpt"))
        .acting_as(&reader)
        .json(settings())
        .await
        .assert_forbidden();
    app.post(shop.url("/language-models/gpt/test"))
        .acting_as(&reader)
        .await
        .assert_forbidden();
    app.delete(shop.url("/language-models/gpt"))
        .acting_as(&reader)
        .await
        .assert_forbidden();

    Ok(())
}
