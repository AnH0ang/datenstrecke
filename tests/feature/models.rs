use app::access::Environments;
use app::models::{
    AuditEntry, CheckResult, CheckStatus, ModelNote, Pointer, Severity, Snapshot, SnapshotKind, SnapshotManifest, User,
};
use laravel::model::create;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;
use laravel::time::Timestamp;
use serde_json::Value;

use crate::support::Shop;
use crate::support::contract::Fits;

/// A version of a model as a training would have recorded it.
async fn version(shop: &Shop, fingerprint: &str, changes: Value) -> laravel::Result<Snapshot> {
    let mut manifest = json!({
        "model": {
            "uri": "models:/churn_model/3", "version": "3", "run_id": "r1", "task": "classification",
            "target": "churned", "features": ["age", "plan"], "classes": [false, true], "metric": "auc",
            "schema_": { "age": "Int64", "plan": "String" }, "params": { "depth": 3, "rate": 0.123_456 },
            "trained_on": "train@f0", "lock": "abc",
        },
        "report": {
            "importance": [["age", 0.6]],
            "warnings": [{ "code": "few_rows", "message": "Only 80 rows" }],
        },
    });
    merge(&mut manifest, changes);

    snapshot(
        shop,
        "churn_model",
        fingerprint,
        SnapshotKind::Model,
        json!({}),
        manifest,
    )
    .await
}

/// `measured` is the fingerprint of a version.
async fn evaluation(shop: &Shop, fingerprint: &str, measured: &str) -> laravel::Result<Snapshot> {
    let report = json!({
        "metric": "roc_auc",
        "losses": [{ "feature": "age", "loss": 0.21, "spread": 0.01 }],
        "groups": [{
            "column": "country",
            "groups": [{ "value": "a|b", "rows": 30, "metrics": { "f1": 0.5, "roc_auc": 0.7 } }],
        }],
        "fairness": [{ "column": "sex", "outcome": "True", "measures": { "demographic_parity": 0.75 } }],
        "warnings": [],
    });
    let inputs = json!({ "churn_model": measured, "test": "t0" });

    snapshot(
        shop,
        "evaluation",
        fingerprint,
        SnapshotKind::Evaluation,
        inputs,
        json!({ "report": report }),
    )
    .await
}

async fn snapshot(
    shop: &Shop,
    node: &str,
    fingerprint: &str,
    kind: SnapshotKind,
    inputs: Value,
    manifest: Value,
) -> laravel::Result<Snapshot> {
    let metrics = if kind == SnapshotKind::Model {
        json!({ "auc": 0.9, "log_loss": 0.4 })
    } else {
        json!({ "roc_auc": 0.8, "log_loss": 0.5, "profit": 4.5 })
    };
    let snapshot = create!(Snapshot {
        project_id: shop.project.id,
        node,
        fingerprint,
        kind,
        size: 0,
        duration: 1.5,
        environment: "work",
        columns: Vec::<String>::new(),
        metrics: serde_json::from_value::<indexmap::IndexMap<String, f64>>(metrics)?,
        inputs: serde_json::from_value::<indexmap::IndexMap<String, String>>(inputs)?,
        built_at: "2026-12-01T08:30:00Z".parse::<Timestamp>()?,
    })
    .await?;
    create!(SnapshotManifest {
        snapshot_id: snapshot.id,
        manifest
    })
    .await?;

    Ok(snapshot)
}

fn merge(whole: &mut Value, changes: Value) {
    match (whole, changes) {
        (Value::Object(whole), Value::Object(changes)) => {
            for (name, change) in changes {
                merge(whole.entry(name).or_insert(Value::Null), change);
            }
        }
        (whole, change) => *whole = change,
    }
}

async fn check(shop: &Shop, key: &str, status: CheckStatus, severity: Severity, at: i64) -> laravel::Result<()> {
    create!(CheckResult {
        project_id: shop.project.id,
        environment: "prod",
        node: "churn_model",
        fingerprint: "f1",
        key,
        place: 0,
        kind: "drift",
        label: format!("{key} is small"),
        severity,
        status,
        created_at: laravel::now().plus(at.seconds()),
    })
    .await?;

    Ok(())
}

fn code(response: &TestResponse) -> Value {
    response.json()["code"].clone()
}

#[laravel::test]
async fn a_model_with_its_versions_and_reports(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let get = async |path: &str| app.get(shop.url(path)).acting_as(&shop.owner).await;
    let first = version(&shop, "f1", json!({})).await?;
    let changes =
        json!({ "model": { "metric": "auc", "minimize": true, "recipe": { "members": [{ "estimator": "a.B" }] } } });
    version(&shop, "f2", changes).await?;
    evaluation(&shop, "e1", "f1").await?;
    check(&shop, "drift", CheckStatus::Failed, Severity::Error, 0).await?;
    check(&shop, "drift", CheckStatus::Passed, Severity::Error, 1).await?;

    for environment in ["work", "prod"] {
        create!(Pointer {
            project_id: shop.project.id,
            environment,
            node: "churn_model",
            fingerprint: "f1",
            snapshot_id: first.id
        })
        .await?;
    }

    let found = get("/models/churn_model?env=work").await;
    found.assert_ok().assert_fits("model_get");
    let versions = found.json()["versions"].as_array().unwrap().clone();
    let of = |fingerprint: &str| {
        versions
            .iter()
            .find(|version| version["snapshot"]["fingerprint"] == fingerprint)
            .unwrap()
    };
    let (one, two) = (of("f1"), of("f2"));
    assert_eq!(found.json()["card"]["updated_at"], Value::Null);
    assert_eq!((&one["classes"], &one["tags"]), (&json!(["False", "True"]), &json!([])));
    assert_eq!(one["environments"], json!(["prod", "work"]));
    // Only the newest result of a check counts.
    assert_eq!(
        (one["checks"].as_array().unwrap().len(), &one["checks"][0]["status"]),
        (1, &json!("passed"))
    );
    // A version from before forms existed knows its features and their types.
    assert_eq!(
        one["inputs"][0],
        json!({ "name": "age", "type": "Int64", "typical": null, "min": null, "max": null, "choices": [] })
    );
    assert_eq!(one["warnings"][0]["code"], "few_rows");
    assert_eq!(
        (&one["minimized"], &one["estimators"]),
        (&json!(["log_loss"]), &json!([]))
    );
    assert_eq!(
        (&two["minimized"], &two["estimators"]),
        (&json!(["auc", "log_loss"]), &json!(["a.B"]))
    );
    assert_eq!(
        (&one["evaluations"][0]["minimized"], &two["evaluations"]),
        (&json!(["log_loss"]), &json!([]))
    );

    let evaluated = get("/evaluations/evaluation/e1?env=work").await;
    evaluated.assert_ok().assert_fits("evaluation_get");
    assert_eq!(evaluated.json()["report"]["losses"][0]["feature"], "age");
    // A model is no evaluation, and the other way round.
    get("/evaluations/churn_model/f1?env=work").await.assert_not_found();
    get("/models/evaluation/versions/e1/card?env=work")
        .await
        .assert_not_found();
    // Nobody has trained it yet.
    let nothing = get("/models/totals?env=work").await;
    nothing.assert_ok().assert_fits("model_get");
    assert_eq!(nothing.json()["versions"], json!([]));

    Ok(())
}

#[laravel::test]
async fn the_card_says_what_is_known_and_what_was_written(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let put = async |path: &str, body: Value| app.put(shop.url(path)).acting_as(&shop.owner).json(body).await;
    version(&shop, "f1", json!({})).await?;
    evaluation(&shop, "e1", "f1").await?;

    let note = put(
        "/models/churn_model/versions/f1/note",
        json!({ "text": " Trained after the price change ", "tags": ["Spring", "spring ", "eu"] }),
    )
    .await;
    note.assert_ok().assert_fits("model_note_set");
    assert_eq!(
        (&note.json()["text"], &note.json()["tags"]),
        (&json!("Trained after the price change"), &json!(["spring", "eu"]))
    );
    put(
        "/models/churn_model/versions/f1/note",
        json!({ "text": "Trained again", "tags": [] }),
    )
    .await
    .assert_ok();
    assert_eq!(ModelNote::query().count().await?, 1);

    let card = json!({ "purpose": "Whom to call", "limitations": "", "contact": "" });
    let written = put("/models/churn_model/card", card.clone()).await;
    written.assert_ok().assert_fits("model_card_set");
    assert_eq!(written.json()["editor"], shop.owner.label());
    let refused = put("/models/totals/card", card).await;
    assert_eq!((refused.status().as_u16(), code(&refused)), (422, json!("not_a_model")));
    put(
        "/models/churn_model/card",
        json!({ "purpose": "", "limitations": "", "contact": "x".repeat(201) }),
    )
    .await
    .assert_invalid(&["contact"]);
    put(
        "/models/churn_model/card",
        json!({ "purpose": "Whom to call", "limitations": "", "contact": "Ada" }),
    )
    .await
    .assert_ok();

    let exported = app
        .get(shop.url("/models/churn_model/versions/f1/card?env=work"))
        .acting_as(&shop.owner)
        .await;
    exported.assert_ok().assert_fits("model_card_export");
    let text = exported.json()["markdown"].as_str().unwrap().to_owned();
    assert!(
        text.starts_with("# churn_model, version 3\n\n## Purpose\n\nWhom to call\n"),
        "{text}"
    );

    for line in [
        "Nobody has written them down yet.",
        "| Predicts | churned, a classification |",
        "| Trained at | 2026-12-01 08:30 UTC |",
        "| Contact | Ada |",
        "| depth | 3 |",
        "| rate | 0.1235 |",
        "| Metric | Validation | evaluation |",
        "| roc_auc |  | 0.8 |",
        "| age | 0.21 |",
        // The metric that decides comes first, and a value must not break the table.
        r"| a\|b | 30 | 0.7 | 0.5 |",
        "| Gets the outcome as often | 0.75 |",
        "- Only 80 rows",
        "Trained again",
    ] {
        assert!(text.lines().any(|found| found == line), "{line} is not in\n{text}");
    }

    assert!(!text.contains("## Checks"));

    Ok(())
}

#[laravel::test]
async fn a_failed_check_holds_a_version_back(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    version(&shop, "f1", json!({})).await?;
    let promote = async |environment: &str| {
        app.put(shop.url(&format!("/models/churn_model/pointer?env={environment}")))
            .acting_as(&shop.owner)
            .json(json!({ "fingerprint": "f1" }))
            .await
    };
    check(&shop, "drift", CheckStatus::Failed, Severity::Error, 0).await?;
    check(&shop, "rows", CheckStatus::Failed, Severity::Warn, 0).await?;
    let refused = promote("prod").await;
    assert_eq!(
        (code(&refused), &refused.json()["message"]),
        (
            json!("checks_failed"),
            &json!("This version failed a check in prod: drift is small")
        )
    );
    assert_eq!(Pointer::query().count().await?, 0);
    promote("work").await.assert_ok().assert_fits("model_pointer_move");

    // A warning and an old failure do not.
    check(&shop, "drift", CheckStatus::Passed, Severity::Error, 1).await?;
    promote("prod").await.assert_ok();
    let moved = AuditEntry::query()
        .filter(AuditEntry::operation.eq("pointers.move") & AuditEntry::environment.eq("prod"))
        .first_or_fail()
        .await?;
    assert_eq!(moved.target, "churn_model@f1");

    Ok(())
}

#[laravel::test]
async fn a_version_from_before_there_was_a_leaderboard(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let get = async |path: &str| app.get(shop.url(path)).acting_as(&shop.owner).await;
    version(&shop, "f1", json!({})).await?;
    let entry = json!({
        "name": "knn", "ensemble": null, "members": [], "folds": [], "trials": 1, "seconds": 0.5,
        "metrics": { "accuracy": 0.8, "auc": 0.9, "f1": 0.7 },
    });
    let report = json!({ "folds": [entry["metrics"]], "leaderboard": [entry] });
    version(&shop, "f2", json!({ "report": report })).await?;

    let old = get("/models/churn_model/training?env=work&fingerprint=f1").await;
    old.assert_ok().assert_fits("model_training_get");
    assert_eq!(
        old.json(),
        json!({ "metric": "auc", "minimize": false, "folds": [], "leaderboard": [], "trials": [], "classes": [] })
    );
    let new = get("/models/churn_model/training?env=work&fingerprint=f2").await;
    new.assert_ok().assert_fits("model_training_get");
    let names = |metrics: &Value| metrics.as_object().unwrap().keys().cloned().collect::<Vec<_>>();
    assert_eq!(names(&new.json()["folds"][0]), ["auc", "f1", "accuracy"]);
    assert_eq!(
        names(&new.json()["leaderboard"][0]["metrics"]),
        ["auc", "f1", "accuracy"]
    );

    Ok(())
}

#[laravel::test]
async fn seeing_rows_takes_the_scope_for_rows(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    version(&shop, "f1", json!({})).await?;
    evaluation(&shop, "e1", "f1").await?;
    let viewer = User::factory().create().await?;
    shop.grant(&viewer, &["model:read"], Environments::All).await?;
    app.get(shop.url("/models/churn_model?env=work"))
        .acting_as(&viewer)
        .await
        .assert_ok();

    for path in [
        "/evaluations/evaluation/e1/rows?env=work",
        "/models/churn_model/versions/f1/counterfactuals?env=work",
        "/models/churn_model/notebooks",
    ] {
        app.post(shop.url(path))
            .acting_as(&viewer)
            .json(json!({ "row": {} }))
            .await
            .assert_forbidden();
    }

    for path in [
        "/models/churn_model/versions/f1/note",
        "/models/churn_model/card",
        "/models/churn_model/pointer?env=work",
    ] {
        app.put(shop.url(path))
            .acting_as(&viewer)
            .json(json!({}))
            .await
            .assert_forbidden();
    }

    Ok(())
}

const FLOW: &str = "
datasets:
  people: {connection: project, path: people.csv}
transforms:
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: leaving}
    target: leaves
    estimator: sklearn.tree.DecisionTreeClassifier
    params: {max_depth: 3}
  judge:
    type: evaluate
    inputs: {model: leaving, data: people}
    outputs: {evaluation: verdict}
";

#[laravel::test]
async fn a_trained_model_answers_every_question(app: Application) -> laravel::Result<()> {
    let shop = Shop::with(FLOW).await?;
    let rows = (0..300).map(|row| {
        let (spend, plan) = (row % 100, ["free", "pro", "pro"][row % 3]);

        format!("{spend}.0,{plan},{}\n", spend < 40)
    });
    shop.upload(
        "people.csv",
        &("spend,plan,leaves\n".to_owned() + &rows.collect::<String>()),
    )?;
    let run = shop.build("prod").await?;
    assert_eq!(run.error, "");

    let get = async |path: &str| app.get(shop.url(path)).acting_as(&shop.owner).await;
    let post = async |path: &str, body: Value| app.post(shop.url(path)).acting_as(&shop.owner).json(body).await;
    let model = get("/models/leaving?env=prod").await;
    model.assert_ok().assert_fits("model_get");
    let version = model.json()["versions"][0].clone();
    assert_eq!(
        (&version["inputs"][0]["typical"], &version["inputs"][1]["typical"]),
        (&json!(50.0), &json!("pro"))
    );
    assert_eq!(version["environments"], json!(["prod"]));
    let own = version["snapshot"]["fingerprint"].as_str().unwrap().to_owned();
    let measured = version["evaluations"][0]["fingerprint"].as_str().unwrap().to_owned();
    let address = |rest: &str| format!("/models/leaving/versions/{own}{rest}");

    let row = json!({ "spend": 10, "plan": "pro" });
    let score = post(&address("/score?env=prod"), json!({ "row": row })).await;
    score.assert_ok().assert_fits("model_score");
    assert_eq!(
        (&score.json()["prediction"], &score.json()["reasons"][0]["feature"]),
        (&json!(true), &json!("spend"))
    );
    let wrong = post(&address("/score?env=prod"), json!({ "row": { "spend": "much" } })).await;
    wrong.assert_status(422);
    assert_eq!(wrong.json()["message"], "much is no value for spend, which is Float64");

    let wish = address("/counterfactuals?env=prod");
    let changes = post(&wish, json!({ "row": row, "outcome": "False" })).await;
    changes.assert_ok().assert_fits("model_counterfactual_list");
    assert_eq!(
        changes.json()["found"][0]["changes"],
        json!([{ "feature": "spend", "before": 10.0, "after": 40.0 }])
    );
    assert_eq!(code(&post(&wish, json!({ "row": {} })).await), "no_wish");

    let tree = get(&address("/tree?env=prod&depth=2")).await;
    tree.assert_ok().assert_fits("model_tree_get");
    assert_eq!(tree.json()["tree"]["nodes"][1]["rule"], "spend ≤ 39.5");
    get("/models/leaving/versions/gone/tree?env=prod")
        .await
        .assert_not_found();

    let evaluated = get(&format!("/evaluations/verdict/{measured}?env=prod")).await;
    evaluated.assert_ok().assert_fits("evaluation_get");
    let cell = json!({ "actual": "True", "limit": 2 });
    let rows = post(&format!("/evaluations/verdict/{measured}/rows?env=prod"), cell).await;
    rows.assert_ok().assert_fits("evaluation_row_list");
    assert_eq!(
        (&rows.json()["total"], rows.json()["rows"].as_array().unwrap().len()),
        (&json!(120), 2)
    );

    let training = get(&format!("/models/leaving/training?env=prod&fingerprint={own}")).await;
    training.assert_ok().assert_fits("model_training_get");
    get(&address("/card?env=prod"))
        .await
        .assert_ok()
        .assert_fits("model_card_export");

    let code = get(&format!("/models/leaving/code?env=prod&fingerprint={own}")).await;
    code.assert_ok().assert_fits("model_code_get");
    let text = code.json()["code"].as_str().unwrap().to_owned();
    assert!(
        text.contains("max_depth=3") && text.contains("ds.dataset(\"people\")"),
        "{text}"
    );

    let body = json!({ "branch": "work", "name": "again", "fingerprint": own });
    shop.repository()?.create_branch("work", "main")?;
    let added = post("/models/leaving/notebooks", body.clone()).await;
    added.assert_created().assert_fits("model_notebook_create");
    assert_eq!(added.json()["path"], "notebooks/again.py");
    assert_eq!(shop.repository()?.text("work", "notebooks/again.py")?.0, text);
    post("/models/leaving/notebooks", body).await.assert_status(409);

    Ok(())
}
