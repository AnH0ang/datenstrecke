use app::actions::workers;
use app::models::{Binding, BindingKind, Channel, Connection, Pool, RunStep, StepStatus, User};
use app::seeders;
use laravel::db;
use laravel::http::client;
use laravel::mail;
use laravel::model::update;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;

use crate::support::Shop;
use crate::support::contract::Fits;

async fn set(app: &Application, shop: &Shop, name: &str, body: serde_json::Value) -> TestResponse {
    app.put(shop.url(&format!("/connections/{name}")))
        .acting_as(&shop.owner)
        .json(body)
        .await
}

fn s3() -> serde_json::Value {
    json!({
        "type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": " hush "
    })
}

async fn binding(name: &str, kind: BindingKind) -> laravel::Result<Binding> {
    let connection = Connection::query()
        .filter(Connection::name.eq(name))
        .first_or_fail()
        .await?;

    connection
        .bindings()
        .filter(Binding::kind.eq(kind))
        .first_or_fail()
        .await
}

#[laravel::test]
async fn a_connection_is_set_listed_tested_and_deleted(app: Application) -> laravel::Result<()> {
    let flow = crate::support::FLOW.replace("connection: project", "connection: files");
    let shop = Shop::with(&flow).await?;
    let made = set(
        &app,
        &shop,
        "files",
        json!({ "description": "Files", "prod": { "type": "local", "root": "uploads" } }),
    )
    .await;
    made.assert_ok().assert_fits("connection_set").assert_json(json!({
        "name": "files",
        "used_by": ["orders"],
        "bindings": [{ "kind": "prod", "type": "local", "config": { "root": "uploads" }, "secrets": [], "tested_at": null }]
    }));

    let test = |kind: &str| {
        app.post(shop.url("/connections/files/test"))
            .acting_as(&shop.owner)
            .json(json!({ "kind": kind }))
    };
    test("prod")
        .await
        .assert_ok()
        .assert_fits("connection_test")
        .assert_exact_json(json!({ "ok": true, "error": "", "entries": 1 }));
    test("dev").await.assert_json(json!({
        "code": "no_branch", "message": "Create a branch first. Dev bindings are used on branches"
    }));
    shop.repository()?.create_branch("work", "main")?;
    test("dev")
        .await
        .assert_exact_json(json!({ "ok": false, "error": "No connection files", "entries": 0 }));

    let listed = app.get(shop.url("/connections")).acting_as(&shop.owner).await;
    listed.assert_ok().assert_fits("connection_list");
    assert!(!listed.json()["connections"][0]["bindings"][0]["tested_at"].is_null());

    let gone = || app.delete(shop.url("/connections/files")).acting_as(&shop.owner);
    gone().await.assert_no_content();
    gone().await.assert_not_found();
    test("prod").await.assert_not_found();

    Ok(())
}

#[laravel::test]
async fn a_failed_test_is_remembered(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    // Nothing listens there.
    let nowhere = json!({
        "type": "database", "url": "postgresql://etl@127.0.0.1:1/shop", "password": "hush"
    });
    set(&app, &shop, "crm", json!({ "prod": nowhere })).await.assert_ok();
    let test = app
        .post(shop.url("/connections/crm/test"))
        .acting_as(&shop.owner)
        .json(json!({ "kind": "prod" }))
        .await;
    test.assert_ok()
        .assert_fits("connection_test")
        .assert_json(json!({ "ok": false, "entries": 0 }))
        .assert_dont_see("hush");
    let remembered = binding("crm", BindingKind::Prod).await?;
    assert_eq!(json!(remembered.test_error), test.json()["error"]);
    assert!(remembered.tested_at.is_some() && !remembered.test_error.is_empty());

    Ok(())
}

#[laravel::test]
async fn secrets_are_encrypted_and_never_read_back(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let made = set(&app, &shop, "lake", json!({ "prod": s3() })).await;
    made.assert_ok().assert_dont_see("hush").assert_json(json!({
        "bindings": [{ "secrets": ["secret_access_key"], "config": { "bucket": "lake" } }]
    }));
    app.get(shop.url("/connections"))
        .acting_as(&shop.owner)
        .await
        .assert_dont_see("hush");
    let stored = db::query!("SELECT secrets || config::text FROM connection_bindings")
        .select_one_as::<(String,)>()
        .await?
        .unwrap();
    assert!(!stored.0.contains("hush"));
    // A password can begin or end with a space.
    let binding = binding("lake", BindingKind::Prod).await?;
    assert_eq!(binding.secrets["secret_access_key"], " hush ");

    Ok(())
}

#[laravel::test]
async fn a_left_out_secret_keeps_its_value(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    set(
        &app,
        &shop,
        "lake",
        json!({ "description": "Lake", "prod": s3(), "dev": s3() }),
    )
    .await;
    let hush = async || -> laravel::Result<Option<String>> {
        Ok(binding("lake", BindingKind::Prod)
            .await?
            .secrets
            .get("secret_access_key")
            .cloned())
    };

    for given in [None, Some(""), Some("new")] {
        let mut body = json!({ "type": "s3", "bucket": "lake2" });

        if let Some(given) = given {
            body["secret_access_key"] = given.into();
        }

        set(&app, &shop, "lake", json!({ "prod": body })).await.assert_ok();
        let expected = given.filter(|given| !given.is_empty()).unwrap_or(" hush ");
        assert_eq!(hush().await?.as_deref(), Some(expected));
    }

    // Another type has other secrets, and what is not named stays as it is.
    set(
        &app,
        &shop,
        "lake",
        json!({ "prod": { "type": "gcs", "bucket": "lake" } }),
    )
    .await
    .assert_ok()
    .assert_json_count_at("bindings", 2);
    assert_eq!(hush().await?, None);
    set(&app, &shop, "lake", json!({ "prod": s3() })).await;
    set(&app, &shop, "lake", json!({ "prod": null }))
        .await
        .assert_json(json!({ "bindings": [{ "kind": "dev" }] }))
        .assert_json_count_at("bindings", 1);

    Ok(())
}

#[laravel::test]
async fn a_local_connection_stays_in_its_project(app: Application) -> laravel::Result<()> {
    let (shop, other) = (Shop::open().await?, Shop::open().await?);
    let local = |root: &str| json!({ "dev": { "type": "local", "root": root } });

    for root in ["../other", "a/../../x", &format!("../{}/uploads", other.project.slug)] {
        set(&app, &shop, "x", local(root))
            .await
            .assert_unprocessable()
            .assert_json(json!({
                "code": "invalid_path", "message": "The folder must stay inside the data folder of the project"
            }));
    }

    // Nothing is left of a connection that was refused.
    assert_eq!(Connection::query().count().await?, 0);
    set(&app, &shop, "x", local("/etc"))
        .await
        .assert_json(json!({ "bindings": [{ "config": { "root": "etc" } }] }));
    assert!(shop.project.data_folder().join("etc").is_dir());

    // A link that leads out is no way out, neither when the connection is made nor when it is used.
    let link = shop.project.data_folder().join("link");
    std::os::unix::fs::symlink(other.project.data_folder(), &link)?;
    set(&app, &shop, "x", local("link/uploads"))
        .await
        .assert_json_path("code", "invalid_path");
    std::fs::remove_file(&link)?;
    set(&app, &shop, "x", local("link")).await.assert_ok();
    std::fs::remove_dir(&link)?;
    std::os::unix::fs::symlink(other.project.data_folder(), &link)?;
    shop.repository()?.create_branch("work", "main")?;
    app.get(shop.url("/connections/x/browse?env=work"))
        .acting_as(&shop.owner)
        .await
        .assert_json_path("code", "invalid_path");

    Ok(())
}

#[laravel::test]
async fn every_mistake_is_named_with_its_field(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    set(&app, &shop, "x", json!({ "dev": { "type": "ftp" } }))
        .await
        .assert_unprocessable()
        .assert_json(json!({ "code": "unknown_type", "message": "Unknown connection type ftp" }));
    let wrong = json!({ "type": "mysql", "host": "db", "user": "etl", "port": "x", "encryption": "maybe" });
    let refused = set(&app, &shop, "x", json!({ "prod": wrong })).await;
    refused
        .assert_unprocessable()
        .assert_json_path("code", "invalid_connection");
    let mut subjects: Vec<_> = refused.json()["details"]
        .as_array()
        .unwrap()
        .iter()
        .map(|detail| detail["subject"].as_str().unwrap().to_owned())
        .collect();
    subjects.sort();
    assert_eq!(subjects, ["prod.database", "prod.encryption", "prod.port"]);

    set(&app, &shop, "project", json!({}))
        .await
        .assert_json_path("code", "reserved_name");
    set(&app, &shop, "Lake", json!({})).await.assert_invalid(&["name"]);
    set(&app, &shop, "lake", json!({})).await.assert_ok();

    Ok(())
}

#[laravel::test]
async fn the_files_of_a_connection_can_be_browsed(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let browse = |place: &str| {
        app.get(shop.url(&format!("/connections/{place}")))
            .acting_as(&shop.owner)
    };

    browse("project/browse?env=prod")
        .await
        .assert_ok()
        .assert_fits("connection_browse")
        .assert_json(json!({ "entries": [{ "name": "orders.csv", "path": "orders.csv", "kind": "file" }] }));
    browse("project/browse?env=prod&prefix=../..")
        .await
        .assert_unprocessable();
    browse("nothing/browse?env=prod")
        .await
        .assert_json_path("code", "unknown_connection");
    browse("project/browse").await.assert_unprocessable();

    // A project where nobody has uploaded anything yet.
    std::fs::remove_dir_all(shop.project.data_folder())?;
    browse("project/browse?env=prod")
        .await
        .assert_ok()
        .assert_exact_json(json!({ "entries": [] }));

    Ok(())
}

async fn channel(app: &Application, shop: &Shop, name: &str, body: serde_json::Value) -> TestResponse {
    app.put(shop.url(&format!("/channels/{name}")))
        .acting_as(&shop.owner)
        .json(body)
        .await
}

#[laravel::test]
async fn the_address_of_a_webhook_is_a_secret(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let address = "https://hooks.example.com/T/secret";
    channel(&app, &shop, "alerts", json!({ "kind": "slack", "url": address }))
        .await
        .assert_ok()
        .assert_fits("channel_set")
        .assert_json(json!({ "target": "hooks.example.com", "kind": "slack" }))
        .assert_dont_see("secret");
    // The address keeps its value when it is left out.
    channel(&app, &shop, "alerts", json!({ "kind": "webhook" }))
        .await
        .assert_ok()
        .assert_json(json!({ "target": "hooks.example.com", "kind": "webhook" }));
    let stored = Channel::query().first_or_fail().await?;
    assert_eq!(stored.url.as_ref().map(|url| url.as_str()), Some(address));
    let raw = db::query!("SELECT url FROM channels")
        .select_one_as::<(String,)>()
        .await?
        .unwrap();
    assert!(!raw.0.contains("hooks"));

    for body in [
        json!({ "kind": "email", "target": "team" }),
        json!({ "kind": "slack", "url": "hooks.test/secret" }),
        json!({ "kind": "webhook", "url": "ftp://hooks.test/secret" }),
        json!({ "kind": "webhook" }),
    ] {
        channel(&app, &shop, "other", body)
            .await
            .assert_unprocessable()
            .assert_json_path("code", "invalid_channel")
            .assert_dont_see("hooks.test");
    }

    channel(
        &app,
        &shop,
        "team",
        json!({ "kind": "email", "target": "team@example.com" }),
    )
    .await
    .assert_json(json!({ "target": "team@example.com", "sent_at": null, "send_error": "" }));
    app.get(shop.url("/channels"))
        .acting_as(&shop.owner)
        .await
        .assert_ok()
        .assert_fits("channel_list")
        .assert_json_count_at("channels", 2)
        .assert_dont_see("secret");
    app.delete(shop.url("/channels/team"))
        .acting_as(&shop.owner)
        .await
        .assert_no_content();

    Ok(())
}

#[laravel::test]
async fn a_test_message_tells_how_it_went(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    channel(
        &app,
        &shop,
        "hook",
        json!({ "kind": "webhook", "url": "https://hooks.example.com/T/secret" }),
    )
    .await
    .assert_ok();
    let test = |name: &str| {
        app.post(shop.url(&format!("/channels/{name}/test")))
            .acting_as(&shop.owner)
    };

    {
        let web = client::fake();
        let sent = test("hook").await;
        sent.assert_ok()
            .assert_fits("channel_test")
            .assert_json_path("send_error", "");
        assert!(!sent.json()["sent_at"].is_null());
        web.assert_sent(|request| {
            request.url() == "https://hooks.example.com/T/secret"
                && request.data()["event"] == "test"
                && request.data()["title"] == format!("{}: test message", shop.project.slug)
        });
    }

    let failures = [
        (
            client::response().status(500),
            "The channel answered 500 Internal Server Error",
        ),
        (client::response().status(404), "The channel answered 404 Not Found"),
    ];

    for (answer, error) in failures {
        let _web = client::fake().with("*", answer);
        test("hook")
            .await
            .assert_ok()
            .assert_json_path("send_error", error)
            .assert_dont_see("secret");
    }

    {
        let _web = client::fake().with("*", client::failed_connection());
        test("hook")
            .await
            .assert_json_path("send_error", "The channel cannot be reached")
            .assert_dont_see("secret");
    }

    let mail = mail::fake();
    channel(
        &app,
        &shop,
        "team",
        json!({ "kind": "email", "target": "team@example.com" }),
    )
    .await;
    test("team").await.assert_json_path("send_error", "");
    mail.assert_sent_to::<laravel::mail::Message>("team@example.com");
    test("nothing").await.assert_not_found();

    Ok(())
}

#[laravel::test]
async fn pools_show_their_workers_and_what_they_do(app: Application) -> laravel::Result<()> {
    app.seed(seeders::database).await;
    let shop = Shop::open().await?;
    let run = shop.build("prod").await?;
    let busy = run.steps().filter(RunStep::pool.eq("default"));
    let count = busy.clone().count().await?;
    update!(busy {
        status: StepStatus::Running
    })
    .await?;
    workers::seen("host:1", vec!["default".to_owned(), "highmem".to_owned()]).await?;
    workers::seen("host:1", vec!["default".to_owned()]).await?;

    let list = || app.get("/api/v1/pools").acting_as(&shop.owner);
    let shown = list().await;
    shown
        .assert_ok()
        .assert_fits("pool_list")
        .assert_json(json!({ "pools": [
        { "name": "default", "workers": [{ "identity": "host:1" }], "running": count },
    ] }));

    // A worker that says nothing for a minute is gone, and its row goes after an hour.
    app.travel(2.minutes());
    list().await.assert_json(json!({ "pools": [{ "workers": [] }] }));
    app.travel(1.hours());
    workers::seen("host:2", vec!["default".to_owned()]).await?;
    assert_eq!(app::models::Worker::query().count().await?, 1);
    // Only a worker speaks up.
    app.tick("workers").await?;
    assert_eq!(app::models::Worker::query().count().await?, 1);

    Ok(())
}

#[laravel::test]
async fn a_pool_is_described_and_deleted(app: Application) -> laravel::Result<()> {
    app.seed(seeders::database).await;
    let boss = User::factory().create().await?;
    app::actions::access::administrate(&boss).await?;
    let describe = |name: &str, description: &str| {
        app.put(format!("/api/v1/pools/{name}"))
            .acting_as(&boss)
            .json(json!({ "description": description }))
    };

    describe("highmem", "").await.assert_ok().assert_fits("pool_set");
    describe("highmem", "Big ones")
        .await
        .assert_exact_json(json!({ "name": "highmem", "description": "Big ones" }));
    describe("high,mem", "").await.assert_unprocessable();
    assert_eq!(Pool::query().count().await?, 2);
    let delete = |name: &str| app.delete(format!("/api/v1/pools/{name}")).acting_as(&boss);
    delete("highmem").await.assert_no_content();
    delete("highmem").await.assert_not_found();
    delete("default")
        .await
        .assert_unprocessable()
        .assert_json(json!({ "code": "built_in_pool", "message": "Every installation needs this pool" }));
    app.put("/api/v1/pools/x")
        .acting_as(&User::factory().create().await?)
        .json(json!({}))
        .await
        .assert_forbidden();

    Ok(())
}
