use app::access::Environments;
use app::models::User;
use laravel::testing::prelude::*;
use serde_json::Value;

use crate::support::Shop;
use crate::support::contract::Fits;

#[laravel::test]
async fn the_flow_and_what_is_in_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.build("prod").await?;
    let get = async |path: &str| app.get(shop.url(path)).acting_as(&shop.owner).await;

    let graph = get("/graph").await;
    graph.assert_ok().assert_fits("graph_get");
    assert_eq!(graph.json()["nodes"].as_array().unwrap().len(), 3);
    get("/steps").await.assert_ok().assert_fits("step_list");

    let nodes = get("/nodes?env=prod").await;
    nodes.assert_ok().assert_fits("node_list");
    let totals = nodes.json()["nodes"]
        .as_array()
        .unwrap()
        .iter()
        .find(|node| node["node"] == "totals")
        .unwrap()
        .clone();
    assert_eq!(
        (&totals["check_status"], &totals["last_status"]),
        (&json!("passed"), &json!("built"))
    );

    let dataset = get("/nodes/totals?env=prod").await;
    dataset.assert_ok().assert_fits("node_get");
    assert_eq!(dataset.json()["upstream"], json!(["orders"]));
    assert_eq!(dataset.json()["columns"][1]["max"], 17);
    get("/nodes/nothing?env=prod").await.assert_not_found();

    get("/nodes/totals/profile?env=prod")
        .await
        .assert_ok()
        .assert_fits("profile_get");
    get("/nodes/totals/relations?env=prod")
        .await
        .assert_ok()
        .assert_fits("relation_list");
    get("/checks?env=prod").await.assert_ok().assert_fits("check_list");

    Ok(())
}

#[laravel::test]
async fn questions_about_unsaved_text(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let post = async |path: &str, body: Value| app.post(shop.url(path)).acting_as(&shop.owner).json(body).await;
    let saved = post("/checks?env=prod", json!({})).await;
    saved.assert_ok().assert_fits("check_run");
    assert_eq!(saved.json()["schemas"]["totals"]["spent"], "Int64");

    let flow = crate::support::FLOW.replace("SUM(amount)", "MAX(price)");
    let changed = post("/checks?env=prod", json!({ "overrides": { "flows/shop.yaml": flow } })).await;
    changed.assert_ok().assert_fits("check_run");
    assert_eq!(changed.json()["diagnostics"][0]["node"], "sum_orders");

    post("/checks?env=prod", json!({ "overrides": { "steps/x.py": "" } }))
        .await
        .assert_status(422);
    let code = post("/code?env=prod", json!({ "node": "sum_orders" })).await;
    code.assert_ok().assert_fits("code_get");
    assert!(code.json()["code"].as_str().unwrap().contains("group_by"));
    post("/tests?env=prod", json!({}))
        .await
        .assert_ok()
        .assert_fits("test_run");

    Ok(())
}

#[laravel::test]
async fn rows_come_as_arrow_with_what_is_known_about_them(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.build("prod").await?;
    let post = async |path: &str, body: Value| app.post(shop.url(path)).acting_as(&shop.owner).json(body).await;
    let known = |response: &laravel::testing::TestResponse| -> Value {
        serde_json::from_str(response.headers()["x-preview"].to_str().unwrap()).unwrap()
    };

    let preview = post(
        "/previews?env=prod",
        json!({ "node": "sum_orders", "sample": { "kind": "last" } }),
    )
    .await;
    preview
        .assert_ok()
        .assert_header("content-type", "application/vnd.apache.arrow.stream");
    assert_eq!(known(&preview)["rows"], 2);

    let filter = json!([{ "column": "spent", "op": "gt", "value": "10" }]);
    let page = post(
        "/nodes/totals/rows?env=prod",
        json!({ "filters": filter, "sort": "spent" }),
    )
    .await;
    page.assert_ok();
    assert_eq!(known(&page)["total"], 1);
    let wrong = json!([{ "column": "spent", "op": "like", "value": "10" }]);
    post("/nodes/totals/rows?env=prod", json!({ "filters": wrong }))
        .await
        .assert_invalid(&["filters.0.op"]);

    let query = post(
        "/queries?env=prod",
        json!({ "query": "SELECT count(*) AS n FROM totals" }),
    )
    .await;
    query.assert_ok();
    assert_eq!(known(&query)["datasets"], json!(["totals"]));

    let chart = json!({ "node": "totals", "kind": "bar", "x": "customer", "y": "spent", "measure": "sum" });
    post("/charts?env=prod", chart)
        .await
        .assert_ok()
        .assert_fits("chart_create");
    post("/charts?env=prod", json!({ "kind": "bar", "x": "customer" }))
        .await
        .assert_invalid(&["node"]);
    post("/profiles?env=prod", json!({ "node": "totals" }))
        .await
        .assert_ok()
        .assert_fits("profile_run");

    Ok(())
}

#[laravel::test]
async fn a_snapshot_can_be_downloaded(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let get = async |path: &str| app.get(shop.url(path)).acting_as(&shop.owner).await;
    let missing = get("/nodes/totals/data?env=prod").await;
    missing.assert_status(422);
    assert_eq!(missing.json()["code"], "no_snapshot");

    shop.build("prod").await?;
    let csv = get("/nodes/totals/data?env=prod&file=csv").await;
    csv.assert_ok().assert_download("totals.csv");
    assert_eq!(csv.text(), "customer,spent\nada,17\ngrace,5\n");
    let parquet = get("/nodes/totals/data?env=prod").await;
    parquet.assert_ok().assert_header_present("etag");
    assert!(parquet.bytes().starts_with(b"PAR1"));
    assert!(
        get("/nodes/totals/data?env=prod&file=xlsx")
            .await
            .bytes()
            .starts_with(b"PK")
    );

    Ok(())
}

#[laravel::test]
async fn a_table_is_not_loaded_as_a_model(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.build("prod").await?;
    let refused = app
        .get(shop.url("/models/totals/current?env=prod"))
        .acting_as(&shop.owner)
        .await;
    refused.assert_status(422);
    assert_eq!(refused.json()["message"], "totals is not a model");

    Ok(())
}

#[laravel::test]
async fn new_code_is_tried_only_by_who_may_write_it(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let analyst = User::factory().create().await?;
    shop.grant(&analyst, &["dataset:*", "flow:*"], Environments::All)
        .await?;
    let flow = format!(
        "{}
  shout:
    type: python
    inputs: {{data: totals}}
    outputs: {{data: loud}}
    code: |
      def run(data):
          return data
",
        crate::support::FLOW
    );
    let body = json!({ "overrides": { "flows/shop.yaml": flow } });
    let refused = app
        .post(shop.url("/checks?env=prod"))
        .acting_as(&analyst)
        .json(body)
        .await;
    refused.assert_forbidden();
    assert_eq!(refused.json()["message"], "Missing scope code:write");

    Ok(())
}

#[laravel::test]
async fn the_schemas_are_for_everybody(app: Application) {
    for name in ["flow", "manifest", "connection", "check"] {
        let schema = app.get(format!("/api/v1/schema/{name}.json")).await;
        schema.assert_ok().assert_header("content-type", "application/json");
        assert!(schema.json()["$defs"].is_object(), "{name}");
    }
}
