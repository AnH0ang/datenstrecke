use app::access::Environments;
use app::models::{AuditEntry, ChatPart, Conversation, LanguageModelConfig, LanguageModelKind, Project, User};
use laravel::http::client;
use laravel::model::update;
use laravel::str::Uuid;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;
use serde_json::{Value, json};

use crate::support::Shop;
use crate::support::contract::Fits;
use crate::support::language_model::{KEY, Local, calls, connected, says};

const ID: &str = "01973b5e-7c1d-4a43-9f0e-1f3f5a1f2c11";

fn question(id: &str) -> Value {
    json!({ "id": id, "role": "user", "parts": [{ "type": "text", "text": "Add a filter" }] })
}

/// What the Studio sends after it has run a tool.
fn answered(tool: &str, output: &Value) -> Value {
    let part = json!({
        "type": format!("tool-{tool}"), "toolCallId": "c1", "state": "output-available", "input": {}, "output": output,
    });

    json!({ "id": "a1", "role": "assistant", "parts": [{ "type": "step-start" }, part] })
}

async fn send(app: &Application, project: &Project, person: &User, messages: &[Value], editing: bool) -> TestResponse {
    app.post(format!("/api/v1/projects/{}/conversations/{ID}/answers", project.slug))
        .acting_as(person)
        .json(json!({ "language_model": "gpt", "editing": editing, "messages": messages }))
        .await
}

/// The chunks of an answer, as the AI SDK reads them.
fn chunks(answer: &TestResponse) -> Vec<Value> {
    answer.assert_ok();
    let text = String::from_utf8_lossy(answer.bytes());

    text.lines()
        .filter_map(|line| line.strip_prefix("data: "))
        .filter(|data| *data != "[DONE]")
        .map(|data| serde_json::from_str(data).unwrap())
        .collect()
}

fn kinds(chunks: &[Value]) -> Vec<&str> {
    chunks.iter().map(|chunk| chunk["type"].as_str().unwrap()).collect()
}

fn text(chunks: &[Value]) -> String {
    chunks.iter().filter_map(|chunk| chunk["delta"].as_str()).collect()
}

/// The names of the tools that a model was offered.
fn offered(request: &client::Request) -> Vec<String> {
    let tools = request.data()["tools"].as_array().cloned().unwrap_or_default();

    tools
        .iter()
        .map(|tool| tool["function"]["name"].as_str().unwrap().to_owned())
        .collect()
}

#[laravel::test]
async fn the_stream_has_the_parts_that_the_studio_reads(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let _http = client::fake().with("models.example.com/*", says("Hello"));
    let answer = send(&app, &shop.project, &shop.owner, &[question("m1")], true).await;

    assert_eq!(answer.header("content-type"), Some("text/event-stream"));
    assert_eq!(answer.header("x-vercel-ai-ui-message-stream"), Some("v1"));
    assert_eq!(answer.header("cache-control"), Some("no-cache, no-transform"));
    let chunks = chunks(&answer);
    assert_eq!(
        kinds(&chunks),
        [
            "start",
            "data-conversation-saved",
            "start-step",
            "text-start",
            "text-delta",
            "text-end",
            "finish-step",
            "finish",
        ]
    );
    assert!(chunks[0]["messageId"].is_string());
    assert!(answer.bytes().ends_with(b"data: [DONE]\n\n"));

    Ok(())
}

#[laravel::test]
async fn the_studio_runs_the_tools_of_an_answer(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "flow_get", &json!({})))
            .push(says("I see two nodes")),
    );
    let first = chunks(&send(&app, &shop.project, &shop.owner, &[question("m1")], true).await);
    let call = first
        .iter()
        .find(|chunk| chunk["type"] == "tool-input-available")
        .unwrap();
    assert_eq!(
        (&call["toolName"], &call["toolCallId"]),
        (&json!("flow_get"), &json!("c1"))
    );
    assert_eq!(first.last().unwrap()["type"], "finish");

    // The YAML of a flow ends with a line break, an empty text is not the same as none, and rows can hold a zero.
    let result = answered(
        "flow_get",
        &json!({ "nodes": ["orders", "", "\0"], "yaml": "datasets: {}\n" }),
    );
    let second = send(&app, &shop.project, &shop.owner, &[question("m1"), result], true).await;
    let second = chunks(&second);
    assert_eq!(text(&second), "I see two nodes");
    // Another id would show everything before it twice.
    assert_eq!(second[0], json!({ "type": "start" }));
    let told = http.sent()[1].data()["messages"].clone();
    assert_eq!(
        (&told[3]["role"], &told[3]["content"]),
        (
            &json!("tool"),
            &json!(r#"{"nodes":["orders","","\u0000"],"yaml":"datasets: {}\n"}"#)
        )
    );

    let latest = app.get(shop.url("/conversations/latest")).acting_as(&shop.owner).await;
    latest.assert_ok().assert_fits("conversation_latest");
    let latest = latest.json();
    assert_eq!(latest["id"], ID);
    assert_eq!(latest["messages"].as_array().unwrap().len(), 2);
    let parts = &latest["messages"][1]["parts"];
    assert_eq!(parts[1]["output"]["nodes"], json!(["orders", "", "\0"]));
    assert_eq!(parts[3]["text"], "I see two nodes");

    Ok(())
}

#[laravel::test]
async fn a_conversation_belongs_to_one_person(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let _http = client::fake().with("models.example.com/*", says("Hello"));
    send(&app, &shop.project, &shop.owner, &[question("m1")], true)
        .await
        .assert_ok();
    let other = User::factory().create().await?;
    shop.admit(&other).await?;
    let latest = app.get(shop.url("/conversations/latest")).acting_as(&other).await;
    latest.assert_ok().assert_fits("conversation_latest");
    latest.assert_json(json!({ "id": null, "messages": [] }));

    let address = shop.url(&format!("/conversations/{ID}"));
    app.delete(&address).acting_as(&other).await.assert_not_found();
    // Nor can anybody write into it by its id.
    send(&app, &shop.project, &other, &[question("m2")], true)
        .await
        .assert_not_found();
    assert_eq!(shop.project.conversations().first_or_fail().await?.messages.len(), 2);

    app.delete(&address)
        .acting_as(&shop.owner)
        .await
        .assert_no_content()
        .assert_fits("conversation_delete");
    assert_eq!(Conversation::query().count().await?, 0);

    Ok(())
}

#[laravel::test]
async fn the_tools_depend_on_the_mode_the_model_and_the_scopes(app: Application) -> laravel::Result<()> {
    let edits = ["nodes_set", "nodes_delete", "node_rename"];
    let everybody = ["assistant:use", "flow:read", "dataset:read", "connection:read"];
    let cases: [(bool, bool, &[&str], &[&str]); 5] = [
        (true, true, &["*"], &[]),
        (true, false, &["*"], &["preview_create"]),
        (false, true, &["*"], &edits),
        (
            false,
            true,
            &everybody,
            &["nodes_set", "nodes_delete", "node_rename", "preview_create"],
        ),
        (
            true,
            true,
            &["assistant:use", "flow:*", "dataset:*"],
            &["connection_list", "connection_browse"],
        ),
    ];

    for (editing, sees_rows, scopes, missing) in cases {
        let shop = Shop::open().await?;
        connected(&shop.project, sees_rows).await?;
        let person = User::factory().create().await?;
        shop.grant(&person, scopes, Environments::All).await?;
        let http = client::fake().with("models.example.com/*", says("Hello"));
        send_new(&app, &shop.project, &person, editing).await.assert_ok();

        let offered = offered(&http.sent()[0]);
        assert_eq!(offered.len(), 9 - missing.len(), "{scopes:?} {offered:?}");
        assert!(offered.contains(&"schema_get".to_owned()));
        assert!(missing.iter().all(|tool| !offered.contains(&(*tool).to_owned())));
    }

    Ok(())
}

/// In a conversation of its own.
async fn send_new(app: &Application, project: &Project, person: &User, editing: bool) -> TestResponse {
    app.post(format!(
        "/api/v1/projects/{}/conversations/{}/answers",
        project.slug,
        Uuid::now_v7()
    ))
    .acting_as(person)
    .json(json!({ "language_model": "gpt", "editing": editing, "messages": [question("m1")] }))
    .await
}

#[laravel::test]
async fn a_tool_that_was_not_offered_does_not_reach_the_studio(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let _http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "nodes_delete", &json!({ "names": ["orders"] })))
            .push(says("I can only explain")),
    );
    let answer = chunks(&send(&app, &shop.project, &shop.owner, &[question("m1")], false).await);

    assert!(!kinds(&answer).contains(&"tool-input-available"));
    assert!(kinds(&answer).contains(&"tool-input-error"));
    assert_eq!(answer.last().unwrap()["type"], "finish");

    Ok(())
}

#[laravel::test]
async fn rows_of_one_model_do_not_reach_the_next(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let mut model = connected(&shop.project, true).await?;
    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "preview_create", &json!({ "node": "orders" })))
            .push(says("The first one is Ada"))
            .push(says("I can't see rows")),
    );
    let rows = answered("preview_create", &json!({ "rows": [["Ada Lovelace"]] }));
    send(&app, &shop.project, &shop.owner, &[question("m1")], true)
        .await
        .assert_ok();
    send(&app, &shop.project, &shop.owner, &[question("m1"), rows], true)
        .await
        .assert_ok();
    update!(model { sees_rows: false }).await?;
    send(&app, &shop.project, &shop.owner, &[question("m2")], true)
        .await
        .assert_ok();

    let told = |request: usize| String::from_utf8_lossy(http.sent()[request].body()).into_owned();
    assert!(told(1).contains("Ada Lovelace"));
    assert!(!told(2).contains("Ada Lovelace"));
    assert!(told(2).contains("no rows or values"));

    Ok(())
}

#[laravel::test]
async fn the_server_answers_what_the_schema_says(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "schema_get", &json!({ "parts": ["GroupByOp"] })))
            .push(calls("c2", "schema_get", &json!({ "parts": ["Nope"] })))
            .push(says("I know it now")),
    );
    let answer = chunks(&send(&app, &shop.project, &shop.owner, &[question("m1")], true).await);

    assert_eq!(text(&answer), "I know it now");
    let output = answer
        .iter()
        .find(|chunk| chunk["type"] == "tool-output-available")
        .unwrap();
    assert!(output["output"].as_str().unwrap().contains("One row per group"));
    let error = answer
        .iter()
        .find(|chunk| chunk["type"] == "tool-output-error")
        .unwrap();
    assert_eq!(error["errorText"], "No part Nope");
    http.assert_sent_count(3);

    Ok(())
}

#[laravel::test]
async fn a_new_question_goes_on_where_the_last_one_ended(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake().with("models.example.com/*", says("Hello"));
    send(&app, &shop.project, &shop.owner, &[question("m1")], true)
        .await
        .assert_ok();
    // The Studio sends only what is new. The rest is on the server.
    send(&app, &shop.project, &shop.owner, &[question("m2")], true)
        .await
        .assert_ok();
    let told = http.sent()[1].data()["messages"].clone();
    let roles: Vec<_> = told
        .as_array()
        .unwrap()
        .iter()
        .map(|message| &message["role"])
        .collect();

    assert_eq!(roles, ["system", "user", "assistant", "user"]);

    Ok(())
}

#[laravel::test]
async fn a_tool_that_was_stopped_does_not_block_the_next_question(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(calls("c1", "flow_get", &json!({})))
            .push(says("Hello")),
    );
    send(&app, &shop.project, &shop.owner, &[question("m1")], true)
        .await
        .assert_ok();
    let answer = chunks(&send(&app, &shop.project, &shop.owner, &[question("m2")], true).await);

    assert!(!kinds(&answer).contains(&"error"));
    let told = http.sent()[1].data()["messages"].clone();
    assert_eq!(
        told[3],
        json!({ "role": "tool", "tool_call_id": "c1", "content": "The person stopped this" })
    );

    Ok(())
}

#[laravel::test]
async fn an_error_of_the_model_says_what_is_wrong(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let refusal = json!({ "error": { "message": "Incorrect key" } });
    let http = client::fake().with(
        "models.example.com/*",
        client::sequence()
            .push(client::response().status(401).json(refusal))
            .push(says("Hello")),
    );
    let broken = chunks(&send(&app, &shop.project, &shop.owner, &[question("m1")], true).await);
    let last = broken.last().unwrap();
    assert_eq!(
        (&last["type"], &last["errorText"]),
        (
            &json!("error"),
            &json!("The language model answered 401. The key is wrong. Incorrect key")
        )
    );

    // The same question can be asked again.
    let again = chunks(&send(&app, &shop.project, &shop.owner, &[question("m1")], true).await);
    assert_eq!(text(&again), "Hello");
    assert_eq!(http.sent()[1].data()["messages"].as_array().unwrap().len(), 2);

    Ok(())
}

#[laravel::test]
async fn messages_that_make_no_sense_are_refused(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake();
    let refused = send(
        &app,
        &shop.project,
        &shop.owner,
        &[json!({ "id": "m1", "role": "nobody" })],
        true,
    )
    .await;
    refused.assert_unprocessable();
    assert_eq!(refused.json()["code"], "invalid_messages");
    http.assert_nothing_sent();

    Ok(())
}

#[laravel::test]
async fn a_viewer_has_no_assistant(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let viewer = User::factory().create().await?;
    shop.grant(
        &viewer,
        &["flow:read", "dataset:read", "connection:read"],
        Environments::All,
    )
    .await?;

    app.get(shop.url("/conversations/latest"))
        .acting_as(&viewer)
        .await
        .assert_forbidden();
    send(&app, &shop.project, &viewer, &[question("m1")], true)
        .await
        .assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn an_answer_ends_when_the_browser_goes_away(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let mut model = connected(&shop.project, false).await?;
    let piece = json!({ "choices": [{ "index": 0, "delta": { "content": "I will" }, "finish_reason": null }] });
    let mut local =
        Local::sends(|_| format!("HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\n\r\ndata: {piece}\n\n")).await;
    let config = LanguageModelConfig {
        base_url: local.address.clone(),
        ..model.config.clone()
    };
    update!(model { config }).await?;

    let messages = [question("m1")];
    let answer = send(&app, &shop.project, &shop.owner, &messages, true);
    // A test has one connection to the database, so the browser stays until the request has nothing more to write.
    let begun = async {
        local.seen.wait_for(|seen| seen.0 == 1).await.unwrap();
        while AuditEntry::query().count().await.unwrap() == 0 {
            laravel::task::sleep(20.milliseconds()).await;
        }
    };
    tokio::select! {
        _ = answer => panic!("the model never comes to an end"),
        () = begun => {}
    }
    // The model hears that nobody listens...
    local.seen.wait_for(|seen| seen.1 == 1).await.unwrap();

    // ...and what it has written is there for the next question.
    for _ in 0..50 {
        let messages = shop.project.conversations().first_or_fail().await?.messages;
        if messages[1]
            .parts
            .iter()
            .any(|part| matches!(part, ChatPart::Text { text } if text == "I will"))
        {
            return Ok(());
        }
        laravel::task::sleep(20.milliseconds()).await;
    }

    panic!("the beginning of the answer is lost");
}

/// The events of Anthropic for an answer that thinks, and then reads the flow.
fn thinks() -> String {
    let events = [
        json!({ "type": "message_start", "message": { "id": "x", "model": "claude-opus-5-6", "usage": {} } }),
        json!({ "type": "content_block_start", "index": 0, "content_block": { "type": "thinking", "thinking": "" } }),
        json!({ "type": "content_block_delta", "index": 0, "delta": { "type": "signature_delta", "signature": "s1" } }),
        json!({ "type": "content_block_stop", "index": 0 }),
        json!({ "type": "content_block_start", "index": 1,
            "content_block": { "type": "tool_use", "id": "c1", "name": "flow_get", "input": {} } }),
        json!({ "type": "content_block_stop", "index": 1 }),
        json!({ "type": "message_delta", "delta": { "stop_reason": "tool_use" }, "usage": {} }),
        json!({ "type": "message_stop" }),
    ];

    events.map(|event| format!("data: {event}\n\n")).concat()
}

/// Claude refuses signed thoughts after a change of the instructions or the tools.
#[laravel::test]
async fn thoughts_go_back_until_the_tools_change(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let mut model = connected(&shop.project, false).await?;
    let config = LanguageModelConfig {
        model: "claude-opus-5-6".to_owned(),
        base_url: String::new(),
    };
    let kind = LanguageModelKind::Anthropic;
    update!(model { kind, config }).await?;
    let http = client::fake().with("api.anthropic.com/v1/messages", thinks());

    send(&app, &shop.project, &shop.owner, &[question("m1")], true)
        .await
        .assert_ok();
    let result = answered("flow_get", &json!("two nodes"));
    send(&app, &shop.project, &shop.owner, &[question("m1"), result], true)
        .await
        .assert_ok();
    // From "Build" to "Ask".
    send(&app, &shop.project, &shop.owner, &[question("m2")], false)
        .await
        .assert_ok();

    let answer = |request: usize| http.sent()[request].data()["messages"][1]["content"].clone();
    assert_eq!(
        (&answer(1)[0]["type"], &answer(1)[0]["signature"]),
        (&json!("thinking"), &json!("s1"))
    );
    assert_eq!(answer(2)[0]["type"], "tool_use");
    assert!(http.sent().iter().all(|request| request.has_header("x-api-key", KEY)));

    // The Studio has no use for them.
    let latest = app.get(shop.url("/conversations/latest")).acting_as(&shop.owner).await;
    assert!(!String::from_utf8_lossy(latest.bytes()).contains("signature"));

    Ok(())
}

fn without_seats() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_ASSISTANT_ANSWERS", "0")
        .create()
}

#[laravel::test(app = without_seats)]
async fn too_many_answers_at_once_are_refused(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    connected(&shop.project, false).await?;
    let http = client::fake();
    let refused = send(&app, &shop.project, &shop.owner, &[question("m1")], true).await;

    refused.assert_status(503);
    assert!(refused.json()["message"].as_str().unwrap().contains("busy"));
    http.assert_nothing_sent();
    assert_eq!(Conversation::query().count().await?, 0);

    Ok(())
}
