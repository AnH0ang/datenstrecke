use app::access::{Environments, PROD};
use app::models::{MergeRequest, MergeRequestStatus, Run, Trigger, User};
use app::services::git::MAIN;
use laravel::str::Uuid;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;
use serde_json::Value;

use crate::support::contract::Fits;
use crate::support::{FLOW, MANIFEST, Shop, author, changes};

const PATH: &str = "flows/shop.yaml";
/// A transform that holds its code. It goes behind the last one of [`FLOW`].
const CODE: &str = "  double:
    type: python
    inputs: {orders: orders}
    outputs: {data: doubled}
    code: |
      import polars as pl

      def double(orders: pl.DataFrame) -> pl.DataFrame:
          return orders.with_columns(pl.col(\"amount\") * 2)
";

/// Writes a file on a branch, past every check.
fn write(shop: &Shop, branch: &str, path: &str, text: &str) -> laravel::Result<()> {
    shop.repository()?
        .write(branch, &changes(&[(path, text)]), "Edit", &author(), None)?;

    Ok(())
}

async fn post(app: &Application, shop: &Shop, user: &User, path: &str, body: Value) -> TestResponse {
    app.post(shop.url(path)).acting_as(user).json(body).await
}

#[laravel::test]
async fn a_branch_comes_with_an_environment_and_goes_with_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.build(PROD).await?;
    let made = post(&app, &shop, &shop.owner, "/branches", json!({ "name": "dev/ada" })).await;
    made.assert_created().assert_fits("branch_create");
    assert_eq!(made.json()["commit"], shop.repository()?.commit_id(MAIN)?);
    assert_eq!(
        shop.project.current("dev/ada").await?,
        shop.project.current(PROD).await?
    );

    for name in ["prod", "a..b", "-x", "a//b", "x.lock", "a b", "refs/@{1}"] {
        let refused = post(&app, &shop, &shop.owner, "/branches", json!({ "name": name })).await;
        refused.assert_status(422);
        assert_eq!(refused.json()["code"], "branch_name", "{name}");
    }

    post(&app, &shop, &shop.owner, "/branches", json!({ "name": "dev/ada" }))
        .await
        .assert_status(409);
    let unknown = post(
        &app,
        &shop,
        &shop.owner,
        "/branches",
        json!({ "name": "b", "start": "nope" }),
    )
    .await;
    assert_eq!(unknown.json()["code"], "unknown_ref");

    let listed = app.get(shop.url("/branches")).acting_as(&shop.owner).await;
    listed.assert_ok().assert_fits("branch_list");
    let shown: Vec<_> = listed.json()["branches"]
        .as_array()
        .unwrap()
        .iter()
        .map(|branch| {
            (
                branch["name"].as_str().unwrap().to_owned(),
                branch["environment"].as_str().unwrap().to_owned(),
                branch["protected"].as_bool().unwrap(),
                branch["storage"].as_i64().unwrap() > 0,
                branch["last_built_at"].is_string(),
            )
        })
        .collect();
    assert_eq!(
        shown,
        [
            ("main".to_owned(), "prod".to_owned(), true, true, true),
            ("dev/ada".to_owned(), "dev/ada".to_owned(), false, false, false),
        ]
    );

    app.put(shop.url("/merge-request"))
        .acting_as(&shop.owner)
        .json(json!({ "branch": "dev/ada", "title": "One" }))
        .await
        .assert_ok();
    let delete = async |name: &str| {
        app.delete(shop.url(&format!("/branches/{name}")))
            .acting_as(&shop.owner)
            .await
    };
    delete("dev%2Fada").await.assert_no_content();
    assert!(shop.project.current("dev/ada").await?.is_empty());
    let request = MergeRequest::query()
        .filter(MergeRequest::project_id.eq(shop.project.id))
        .first_or_fail()
        .await?;
    assert_eq!(request.status, MergeRequestStatus::Closed);
    delete("dev%2Fada").await.assert_not_found();
    let protected = delete(MAIN).await;
    protected.assert_status(422);
    assert_eq!(protected.json()["code"], "protected_branch");

    Ok(())
}

#[laravel::test]
async fn a_change_names_its_files_and_nodes(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    let copied = format!(
        "{}  copy:\n    type: sync\n    inputs: {{data: totals}}\n    outputs: {{data: extra}}\n",
        FLOW.replace("SUM(amount)", "MAX(amount)")
    );
    write(&shop, "work", PATH, &copied)?;

    let request = app
        .put(shop.url("/merge-request"))
        .acting_as(&shop.owner)
        .json(json!({ "branch": "work", "title": "Take the largest", "description": "" }))
        .await;
    request.assert_ok().assert_fits("merge_request_set");
    let change = app.get(shop.url("/change?branch=work")).acting_as(&shop.owner).await;
    change.assert_ok().assert_fits("change_get");
    let change = change.json();
    assert_eq!((&change["ahead"], &change["behind"]), (&json!(1), &json!(0)));
    assert_eq!(change["request"]["title"], "Take the largest");
    assert_eq!(change["request"]["author"], shop.owner.name);
    let nodes: Vec<_> = change["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .map(|node| ["node", "role", "type", "status"].map(|field| node[field].as_str().unwrap().to_owned()))
        .collect();
    assert_eq!(
        nodes,
        [
            ["copy", "transform", "sync", "added"],
            ["extra", "dataset", "table", "added"],
            ["sum_orders", "transform", "query", "changed"],
        ]
    );
    assert_eq!(change["files"].as_array().unwrap().len(), 1);
    assert_eq!(
        (&change["files"][0]["path"], &change["files"][0]["status"]),
        (&json!(PATH), &json!("changed"))
    );

    // A commit is no branch.
    let commit = shop.repository()?.commit_id("work")?;

    for name in ["nope", &commit] {
        let unknown = app
            .get(shop.url(&format!("/change?branch={name}")))
            .acting_as(&shop.owner)
            .await;
        assert_eq!(unknown.json()["code"], "unknown_ref");
    }

    app.get(shop.url("/change"))
        .acting_as(&shop.owner)
        .await
        .assert_invalid(&["branch"]);

    Ok(())
}

#[laravel::test]
async fn a_merge_request_keeps_its_author(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    let other = User::factory().create().await?;
    shop.admit(&other).await?;
    let set = async |user: &User, body: Value| app.put(shop.url("/merge-request")).acting_as(user).json(body).await;
    set(&shop.owner, json!({ "branch": "work", "title": "One" }))
        .await
        .assert_ok();
    set(
        &other,
        json!({ "branch": "work", "title": "Two", "description": "More" }),
    )
    .await
    .assert_ok()
    .assert_fits("merge_request_set");
    let requests = MergeRequest::query()
        .filter(MergeRequest::project_id.eq(shop.project.id))
        .get()
        .await?;
    assert_eq!(requests.len(), 1);
    assert_eq!(
        (requests[0].title.as_str(), requests[0].author_id),
        ("Two", shop.owner.id)
    );

    for branch in [MAIN, "nope"] {
        let unknown = set(&shop.owner, json!({ "branch": branch, "title": "One" })).await;
        assert_eq!(unknown.json()["code"], "unknown_ref");
    }

    Ok(())
}

#[laravel::test]
async fn conflicts_are_shown_and_resolved(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    write(&shop, "work", PATH, &FLOW.replace("SUM(amount)", "MAX(amount)"))?;
    write(&shop, MAIN, PATH, &FLOW.replace("SUM(amount)", "MIN(amount)"))?;
    let update = async |resolutions: Value| {
        let body = json!({ "branch": "work", "resolutions": resolutions });

        post(&app, &shop, &shop.owner, "/branch-updates", body).await
    };
    let change = app.get(shop.url("/change?branch=work")).acting_as(&shop.owner).await;
    change.assert_fits("change_get");
    let marked = change.json()["conflicts"].clone();
    assert!(marked[PATH].as_str().unwrap().contains("<<<<<<<"));

    let refused = update(json!({})).await;
    refused.assert_status(409);
    assert_eq!(refused.json()["code"], "conflict");
    assert_eq!(refused.json()["details"][0]["message"], PATH);
    let refused = update(marked).await;
    refused.assert_status(422);
    assert_eq!(refused.json()["message"], "Conflict markers are left in the text");
    let publish = post(&app, &shop, &shop.owner, "/merges", json!({ "branch": "work" })).await;
    publish.assert_status(409);
    assert_eq!(publish.json()["code"], "behind_main");

    let done = update(json!({ PATH: FLOW.replace("SUM(amount)", "AVG(amount)") })).await;
    done.assert_ok().assert_fits("branch_update");
    assert_eq!(done.json()["commit"], shop.repository()?.commit_id("work")?);
    let change = app.get(shop.url("/change?branch=work")).acting_as(&shop.owner).await;
    assert_eq!(
        (&change.json()["behind"], &change.json()["conflicts"]),
        (&json!(0), &json!({}))
    );

    Ok(())
}

#[laravel::test]
async fn new_code_in_a_resolution_needs_the_scope_for_code(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;

    for (branch, total, factor) in [("work", "MAX", "* 2"), (MAIN, "MIN", "* 3")] {
        let code = CODE.replace("* 2", factor);
        write(&shop, branch, "steps/a.py", &format!("x = \"{factor}\"\n"))?;
        write(&shop, branch, PATH, &format!("{}{code}", FLOW.replace("SUM", total)))?;
    }

    let analyst = User::factory().create().await?;
    shop.grant(&analyst, &["flow:read", "flow:write"], Environments::All)
        .await?;
    let resolve = async |factor: &str, step: &str| {
        let flow = format!("{FLOW}{}", CODE.replace("* 2", factor));
        let body = json!({ "branch": "work", "resolutions": { PATH: flow, "steps/a.py": step } });

        post(&app, &shop, &analyst, "/branch-updates", body).await
    };
    let refused = resolve("* 4", "x = \"* 2\"\n").await;
    refused.assert_forbidden();
    assert_eq!(refused.json()["message"], "Missing scope code:write");
    resolve("* 3", "import os\n").await.assert_forbidden();
    // The code of either side is no new code.
    resolve("* 3", "x = \"* 2\"\n").await.assert_ok();

    Ok(())
}

#[laravel::test]
async fn a_publish_brings_prod_up_to_date(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    let publish = async |user: &User, build: bool| {
        post(
            &app,
            &shop,
            user,
            "/merges",
            json!({ "branch": "work", "build": build }),
        )
        .await
    };
    let nothing = publish(&shop.owner, false).await;
    assert_eq!(nothing.json()["code"], "nothing_to_do");
    let unknown = post(&app, &shop, &shop.owner, "/merges", json!({ "branch": MAIN })).await;
    assert_eq!(unknown.json()["code"], "unknown_ref");

    let nightly = format!(
        "{MANIFEST}description: Orders per customer\ntriggers:\n  nightly: {{cron: \"0 5 * * *\", build: [totals]}}\n"
    );
    write(&shop, "work", "datenstrecke.yaml", &nightly)?;
    app.put(shop.url("/merge-request"))
        .acting_as(&shop.owner)
        .json(json!({ "branch": "work", "title": "Every night", "description": "At five" }))
        .await
        .assert_ok();
    let publisher = User::factory().create().await?;
    shop.grant(&publisher, &["flow:publish"], Environments::All).await?;
    // To build takes more than to publish.
    publish(&publisher, true).await.assert_forbidden();

    let done = publish(&shop.owner, true).await;
    done.assert_ok().assert_fits("branch_publish");
    let main = shop.repository()?.commit(MAIN)?;
    assert_eq!(
        (done.json()["commit"].as_str().unwrap(), main.message.as_str()),
        (main.id.as_str(), "Every night\n\nAt five")
    );
    let run = Run::find_or_fail(done.json()["run"].as_str().unwrap().parse::<Uuid>()?).await?;
    assert_eq!((run.environment.as_str(), run.commit), (PROD, main.id.clone()));
    let request = MergeRequest::query()
        .filter(MergeRequest::project_id.eq(shop.project.id))
        .first_or_fail()
        .await?;
    assert_eq!(
        (request.status, request.merged_by_id, request.merged_commit),
        (MergeRequestStatus::Merged, Some(shop.owner.id), main.id)
    );
    let triggers = Trigger::query()
        .filter(Trigger::project_id.eq(shop.project.id))
        .get()
        .await?;
    assert_eq!((triggers.len(), triggers[0].name.as_str()), (1, "nightly"));
    let project = app.get(shop.url("")).acting_as(&shop.owner).await;
    assert_eq!(project.json()["description"], "Orders per customer");

    // The merge is a commit that the branch does not have yet.
    let late = publish(&publisher, false).await;
    assert_eq!(late.json()["code"], "behind_main");
    post(&app, &shop, &shop.owner, "/branch-updates", json!({ "branch": "work" }))
        .await
        .assert_ok()
        .assert_fits("branch_update");
    write(&shop, "work", "notes.md", "Later\n")?;
    let later = publish(&publisher, false).await;
    later.assert_ok().assert_fits("branch_publish");
    assert_eq!(later.json()["run"], json!(null));

    Ok(())
}

#[laravel::test]
async fn a_publish_refuses_what_does_not_work(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let before = shop.repository()?.commit_id(MAIN)?;
    shop.repository()?.create_branch("work", MAIN)?;
    let publish = async || post(&app, &shop, &shop.owner, "/merges", json!({ "branch": "work" })).await;

    write(&shop, "work", PATH, &FLOW.replace("SUM(amount)", "SUM(nope)"))?;
    let refused = publish().await;
    refused.assert_status(422);
    assert_eq!(refused.json()["code"], "check_failed");
    let message = refused.json()["message"].as_str().unwrap().to_owned();
    assert!(
        message.starts_with("The check in prod failed. flows/shop.yaml:"),
        "{message}"
    );

    write(&shop, "work", PATH, FLOW)?;
    let test = "sums:\n  transform: sum_orders\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n";
    write(&shop, "work", "tests/shop.yaml", test)?;
    write(&shop, "work", "tests/in.csv", "customer,amount\nada,1\nada,2\n")?;
    write(&shop, "work", "tests/out.csv", "customer,spent\nada,4\n")?;
    let refused = publish().await;
    refused.assert_status(422);
    assert_eq!(refused.json()["code"], "tests_failed");
    let message = refused.json()["message"].as_str().unwrap().to_owned();
    assert!(message.starts_with("1 of 1 flow tests fail. sums: "), "{message}");
    assert_eq!(shop.repository()?.commit_id(MAIN)?, before);

    write(&shop, "work", "tests/out.csv", "customer,spent\nada,3\n")?;
    publish().await.assert_ok();

    Ok(())
}
