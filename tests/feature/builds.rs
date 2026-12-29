use app::access::Environments;
use app::models::{AuditEntry, Outcome, Run, Trigger, User, UserKind};
use laravel::model::create;
use laravel::testing::prelude::*;

use crate::support::Shop;
use crate::support::contract::Fits;

#[laravel::test]
async fn somebody_builds_and_looks_at_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let started = app
        .post(shop.url("/runs?env=prod"))
        .acting_as(&shop.owner)
        .json(json!({ "force": true }))
        .await;
    started.assert_fits("run_create").assert_created();
    let id = started.json()["id"].as_str().unwrap().to_owned();

    let shown = app
        .get(shop.url(&format!("/runs/{id}?env=prod")))
        .acting_as(&shop.owner)
        .await;
    shown.assert_fits("run_get");
    assert_eq!(shown.json()["status"], "succeeded");
    assert_eq!(shown.json()["nodes"][1]["node"], "sum_orders");
    assert!(shown.json()["usual_durations"]["sum_orders"].is_number());

    let listed = app
        .get(shop.url("/runs?env=prod&status=succeeded,failed&starter=person&node=totals"))
        .acting_as(&shop.owner)
        .await;
    listed.assert_fits("run_list");
    assert_eq!(
        (
            &listed.json()["data"][0]["node_count"],
            &listed.json()["data"][0]["node_done"]
        ),
        (&json!(1), &json!(1))
    );
    let nothing = app
        .get(shop.url("/runs?env=prod&node=orders_of_others"))
        .acting_as(&shop.owner)
        .await;
    assert_eq!(nothing.json()["data"], json!([]));

    app.get(shop.url(&format!("/runs/{id}/logs?env=prod&node=sum_orders")))
        .acting_as(&shop.owner)
        .await
        .assert_fits("log_list");
    let late = app
        .post(shop.url(&format!("/runs/{id}/cancel?env=prod")))
        .acting_as(&shop.owner)
        .await;
    late.assert_status(422);
    assert_eq!(late.json()["code"], "run_ended");
    // Another environment does not have this run.
    app.get(shop.url(&format!("/runs/{id}?env=dev")))
        .acting_as(&shop.owner)
        .await
        .assert_not_found();

    Ok(())
}

#[laravel::test]
async fn a_scope_counts_only_where_it_is_held(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let reader = User::factory().create().await?;
    app.get(shop.url("/runs?env=prod")).await.assert_status(401);
    app.get(shop.url("/runs?env=prod"))
        .acting_as(&reader)
        .await
        .assert_forbidden();

    shop.grant(&reader, &["run:read"], Environments::Prod).await?;
    app.get(shop.url("/runs?env=prod")).acting_as(&reader).await.assert_ok();
    app.get(shop.url("/runs?env=dev"))
        .acting_as(&reader)
        .await
        .assert_forbidden();
    app.get(shop.url("/runs"))
        .acting_as(&reader)
        .await
        .assert_invalid(&["env"]);
    app.post(shop.url("/runs?env=prod"))
        .acting_as(&reader)
        .json(json!({}))
        .await
        .assert_forbidden();

    // What was refused is written down, and what was only read is not.
    let entries = AuditEntry::query()
        .filter(AuditEntry::project.eq(&shop.project.slug))
        .get()
        .await?;
    let entries: Vec<_> = entries
        .iter()
        .map(|entry| (entry.operation.as_str(), entry.outcome))
        .collect();
    assert_eq!(entries, [("runs.store", Outcome::Denied)]);

    Ok(())
}

#[laravel::test]
async fn an_approval_waits_in_the_inbox(app: Application) -> laravel::Result<()> {
    let shop = Shop::with(&crate::support::FLOW.replace("unique: [customer]", "approval: prod")).await?;
    let run = shop.build("prod").await?;
    let inbox = app.get("/api/v1/inbox").acting_as(&shop.owner).await;
    inbox.assert_fits("inbox_list");
    assert_eq!(
        (
            &inbox.json()["items"][0]["kind"],
            &inbox.json()["items"][0]["can_decide"]
        ),
        (&json!("approval"), &json!(true))
    );

    let decided = app
        .put(shop.url(&format!("/runs/{}/approvals/totals?env=prod", run.id)))
        .acting_as(&shop.owner)
        .json(json!({ "approve": false, "comment": "Too few" }))
        .await;
    decided.assert_ok().assert_fits("approval_decide");

    // The run has failed because of that, and this is what waits there now.
    let inbox = app.get("/api/v1/inbox").acting_as(&shop.owner).await;
    inbox.assert_fits("inbox_list");
    assert_eq!(inbox.json()["items"][0]["kind"], "run");
    assert_eq!(
        app.get("/api/v1/inbox")
            .acting_as(&User::factory().create().await?)
            .await
            .json()["items"],
        json!([])
    );

    Ok(())
}

#[laravel::test]
async fn a_plan_says_what_a_build_would_do(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let planned = app
        .post(shop.url("/plans?env=prod"))
        .acting_as(&shop.owner)
        .json(json!({ "targets": ["totals"] }))
        .await;
    planned.assert_ok().assert_fits("plan_create");
    assert_eq!(planned.json()["steps"][1]["action"], "build");
    assert_eq!(
        Run::query().filter(Run::project_id.eq(shop.project.id)).count().await?,
        0
    );

    let unknown = app
        .post(shop.url("/plans?env=prod"))
        .acting_as(&shop.owner)
        .json(json!({ "targets": ["nothing"] }))
        .await;
    unknown.assert_status(422);
    assert_eq!(unknown.json()["code"], "unknown_node");

    Ok(())
}

#[laravel::test]
async fn a_trigger_fires_once_when_it_is_due(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let manifest = format!(
        "{}triggers:\n  nightly: {{cron: \"0 3 * * *\", timezone: Europe/Berlin, build: [totals]}}\n",
        crate::support::MANIFEST
    );
    let files = crate::support::changes(&[("datenstrecke.yaml", &manifest)]);
    shop.repository()?
        .write("main", &files, "Every night", &crate::support::author(), None)?;
    app::actions::triggers::sync(&shop.project).await?;
    create!(User {
        kind: UserKind::Service,
        name: "trigger",
        project_id: Some(shop.project.id),
        built_in: true
    })
    .await?;

    let listed = app.get(shop.url("/triggers")).acting_as(&shop.owner).await;
    listed.assert_ok().assert_fits("trigger_list");
    assert!(listed.json()["triggers"][0]["next_run_at"].is_string());

    app::actions::triggers::fire_due().await?;
    assert_eq!(shop.project.runs().count().await?, 0, "it is not due yet");
    app.travel(1.days());
    app::actions::triggers::fire_due().await?;
    app::actions::triggers::fire_due().await?;
    let run = shop.project.runs().first_or_fail().await?;
    assert_eq!(
        (shop.project.runs().count().await?, run.trigger.as_str()),
        (1, "nightly")
    );

    let paused = app
        .patch(shop.url("/triggers/nightly"))
        .acting_as(&shop.owner)
        .json(json!({ "paused": true }))
        .await;
    paused.assert_ok().assert_fits("trigger_pause");
    app.travel(1.days());
    app::actions::triggers::fire_due().await?;
    assert_eq!(shop.project.runs().count().await?, 1);
    app.post(shop.url("/triggers/nightly/runs?env=prod"))
        .acting_as(&shop.owner)
        .await
        .assert_created()
        .assert_fits("trigger_run");

    // A trigger that nobody has written any more goes.
    shop.repository()?.write(
        "main",
        &crate::support::changes(&[("datenstrecke.yaml", crate::support::MANIFEST)]),
        "None",
        &crate::support::author(),
        None,
    )?;
    app::actions::triggers::sync(&shop.project).await?;
    assert_eq!(
        Trigger::query()
            .filter(Trigger::project_id.eq(shop.project.id))
            .count()
            .await?,
        0
    );

    Ok(())
}
