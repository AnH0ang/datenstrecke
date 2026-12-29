use app::access::Environments;
use app::models::User;
use app::services::git::MAIN;
use laravel::http::client::Attachment;
use laravel::testing::TestResponse;
use laravel::testing::prelude::*;
use serde_json::Value;

use crate::support::contract::Fits;
use crate::support::{FLOW, Shop};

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

/// Somebody at work on the branch `work`.
struct Desk {
    app: Application,
    shop: Shop,
}

impl Desk {
    async fn open(app: Application) -> laravel::Result<Self> {
        let shop = Shop::open().await?;
        shop.repository()?.create_branch("work", MAIN)?;

        Ok(Self { app, shop })
    }

    /// Somebody who may write flows and no code.
    async fn analyst(&self) -> laravel::Result<User> {
        let user = User::factory().create().await?;
        self.shop
            .grant(&user, &["flow:read", "flow:write"], Environments::Dev)
            .await?;

        Ok(user)
    }

    fn hash(&self, path: &str) -> Option<String> {
        self.shop
            .repository()
            .unwrap()
            .hashes("work", [path])
            .unwrap()
            .remove(path)
    }

    async fn commit(&self, user: &User, files: Value) -> TestResponse {
        self.app
            .post(self.shop.url("/commits"))
            .acting_as(user)
            .json(json!({ "branch": "work", "message": "Edit", "files": files }))
            .await
    }

    /// Saves one file on top of its newest version.
    async fn save(&self, user: &User, path: &str, content: &str) -> TestResponse {
        let file = json!({ "path": path, "content": content, "base_hash": self.hash(path) });

        self.commit(user, json!([file])).await
    }

    async fn get(&self, path: &str) -> TestResponse {
        self.app.get(self.shop.url(path)).acting_as(&self.shop.owner).await
    }
}

fn paths(files: &Value) -> Vec<&str> {
    files
        .as_array()
        .unwrap()
        .iter()
        .map(|file| file["path"].as_str().unwrap())
        .collect()
}

#[laravel::test]
async fn files_are_read_at_a_branch_or_a_commit(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let first = desk.shop.repository()?.commit_id("work")?;
    desk.save(&desk.shop.owner, "steps/a.py", "x = 1\n")
        .await
        .assert_created();

    let listed = desk.get("/files?ref=work").await;
    listed.assert_ok().assert_fits("file_list");
    assert_eq!(
        paths(&listed.json()["files"]),
        ["datenstrecke.yaml", PATH, "steps/a.py"]
    );
    let before = desk.get(&format!("/files?ref={first}")).await;
    assert_eq!(before.json()["commit"], first);
    assert_eq!(before.json()["files"].as_array().unwrap().len(), 2);
    assert_eq!(
        desk.get("/files").await.json()["commit"],
        first,
        "without a name it is main"
    );

    let flows = desk.get("/flow-files?ref=work").await;
    flows.assert_ok().assert_fits("flow_file_list");
    assert_eq!(paths(&flows.json()["files"]), ["datenstrecke.yaml", PATH]);

    // An address holds the slashes of a path as they are, or written as %2F.
    for path in [PATH, "flows%2Fshop.yaml"] {
        let file = desk.get(&format!("/files/{path}?ref=work")).await;
        file.assert_ok().assert_fits("file_get");
        assert_eq!(file.json(), flows.json()["files"][1]);
        assert_eq!(file.json()["content"], FLOW);
    }

    let missing = desk.get("/files/nope?ref=work").await;
    missing.assert_not_found();
    assert_eq!(missing.json()["code"], "unknown_file");
    let unknown = desk.get("/files?ref=nope").await;
    assert_eq!(unknown.json()["code"], "unknown_ref");

    let commits = desk.get("/commits?ref=work").await;
    commits.assert_ok().assert_fits("commit_list");
    assert_eq!(commits.json()["commits"][0]["message"], "Edit");
    assert_eq!(commits.json()["commits"][0]["email"], json!(desk.shop.owner.email));
    assert_eq!(commits.json()["commits"][1]["id"], first);

    Ok(())
}

#[laravel::test]
async fn a_save_is_formatted_and_committed(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let owner = &desk.shop.owner;
    let messy = FLOW.replace("    type: query\n", "").replace(
        "    outputs: {data: totals}\n",
        "    outputs: {data: totals}   # sums\n    type: query\n",
    );
    let done = desk.save(owner, PATH, &messy).await;
    done.assert_created().assert_fits("commit_create");
    assert_eq!(done.json()["changed"], true);
    let text = done.json()["files"][0]["content"].as_str().unwrap().to_owned();
    assert!(text.find("type: query") < text.find("inputs: {data: orders}"), "{text}");
    assert!(text.contains("# sums"));
    assert_eq!(done.json()["files"][0]["hash"], json!(desk.hash(PATH)));

    // The same text is no commit.
    let same = desk.save(owner, PATH, &text).await;
    same.assert_created().assert_fits("commit_create");
    assert_eq!(same.json()["changed"], false);
    assert_eq!(same.json()["commit"], done.json()["commit"]);

    // Every other file stays as it was written, also an empty one.
    for content in ["\n  x = 1  \n\n", ""] {
        let saved = desk.save(owner, "steps/a.py", content).await;
        saved.assert_created();
        assert_eq!(saved.json()["files"][0]["content"], content);
        assert_eq!(desk.shop.repository()?.text("work", "steps/a.py")?.0, content);
    }

    // `null` deletes a file, and what is not there needs no deletion.
    let hash = desk.hash("steps/a.py");
    let deleted = desk
        .commit(
            owner,
            json!([{ "path": "steps/a.py", "content": null, "base_hash": hash }, { "path": "b.py", "content": null }]),
        )
        .await;
    deleted.assert_created().assert_fits("commit_create");
    assert_eq!(
        deleted.json()["files"],
        json!([{ "path": "steps/a.py", "hash": null, "content": null }])
    );
    assert_eq!(desk.hash("steps/a.py"), None);

    Ok(())
}

#[laravel::test]
async fn an_old_version_is_refused_and_can_be_merged(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let (owner, base) = (&desk.shop.owner, desk.hash(PATH));
    desk.save(owner, PATH, &FLOW.replace("orders.csv", "orders2.csv"))
        .await
        .assert_created();
    let mine = FLOW.replace("SUM(amount)", "MAX(amount)");
    let late = desk
        .commit(owner, json!([{ "path": PATH, "content": mine, "base_hash": base }]))
        .await;
    late.assert_status(409);
    assert_eq!(late.json()["code"], "stale_file");
    assert_eq!(late.json()["details"][0]["message"], PATH);

    let merge = async |content: &str| {
        desk.app
            .post(desk.shop.url("/file-merges"))
            .acting_as(owner)
            .json(json!({ "branch": "work", "path": PATH, "base_hash": base, "content": content }))
            .await
    };
    let merged = merge(&mine).await;
    merged.assert_ok().assert_fits("file_merge");
    assert_eq!(merged.json()["conflict"], false);
    let text = merged.json()["content"].as_str().unwrap().to_owned();
    assert!(text.contains("orders2.csv") && text.contains("MAX(amount)"));
    desk.commit(
        owner,
        json!([{ "path": PATH, "content": text, "base_hash": merged.json()["base_hash"] }]),
    )
    .await
    .assert_created();

    let both = merge(&FLOW.replace("orders.csv", "orders3.csv")).await;
    assert_eq!(both.json()["conflict"], true);
    assert!(both.json()["content"].as_str().unwrap().contains("<<<<<<<"));

    Ok(())
}

#[laravel::test]
async fn what_is_wrong_is_not_saved(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let owner = &desk.shop.owner;
    let before = desk.shop.repository()?.commit_id("work")?;
    let refused = async |path: &str, content: &str| {
        let refused = desk.save(owner, path, content).await;
        refused.assert_status(422);

        (
            refused.json()["code"].as_str().unwrap().to_owned(),
            refused.json()["message"].as_str().unwrap().to_owned(),
        )
    };
    let (code, message) = refused(PATH, &FLOW.replace("inputs: {data: orders}", "inputs: {data: order}")).await;
    assert_eq!(
        (code.as_str(), message.as_str()),
        (
            "invalid_definition",
            "flows/shop.yaml:11: sum_orders: No dataset order. Did you mean orders?"
        )
    );
    let (code, message) = refused(PATH, "datasets: [").await;
    assert_eq!(code, "syntax");
    assert!(message.starts_with("flows/shop.yaml:2: "), "{message}");
    let (code, message) = refused("pyproject.toml", "[project\n").await;
    assert_eq!(code, "syntax");
    assert!(message.starts_with("pyproject.toml: "), "{message}");

    for path in ["../x.yaml", "/etc/passwd", ".git/config", "a/../../b", "a\\b"] {
        assert_eq!(refused(path, "x").await.0, "invalid_path", "{path}");
    }

    let gone = json!([{ "path": "datenstrecke.yaml", "content": null, "base_hash": desk.hash("datenstrecke.yaml") }]);
    assert_eq!(desk.commit(owner, gone).await.json()["code"], "no_manifest");
    desk.commit(owner, json!([])).await.assert_invalid(&["files"]);
    assert_eq!(desk.shop.repository()?.commit_id("work")?, before);

    // `main` changes only through a publish.
    let main = desk
        .app
        .post(desk.shop.url("/commits"))
        .acting_as(owner)
        .json(json!({ "branch": MAIN, "files": [{ "path": "a.md", "content": "a" }] }))
        .await;
    main.assert_status(422);
    assert_eq!(main.json()["code"], "protected_branch");

    Ok(())
}

#[laravel::test]
async fn code_needs_its_own_scope(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let analyst = desk.analyst().await?;
    let refused = desk.save(&analyst, "steps/a.py", "x = 1\n").await;
    refused.assert_forbidden();
    assert_eq!(refused.json()["message"], "Missing scope code:write");
    desk.save(&analyst, "flows/new.yaml", "transforms: {}\n")
        .await
        .assert_created();

    // A flow can hold code as well.
    let with_code = format!("{FLOW}{CODE}");
    desk.save(&analyst, PATH, &with_code).await.assert_forbidden();
    desk.save(&desk.shop.owner, PATH, &with_code).await.assert_created();
    // Everything around the code is a flow like any other, and code may leave without the scope.
    let around = with_code
        .replace("SUM(amount)", "MAX(amount)")
        .replace("double:", "twice:");
    desk.save(&analyst, PATH, &around).await.assert_created();
    desk.save(&analyst, PATH, &with_code.replace("* 2", "* 3"))
        .await
        .assert_forbidden();
    desk.save(&analyst, PATH, FLOW).await.assert_created();

    // Who writes only code writes no flows.
    let coder = User::factory().create().await?;
    desk.shop.grant(&coder, &["code:write"], Environments::All).await?;
    desk.save(&coder, "steps/a.py", "x = 1\n").await.assert_created();
    let refused = desk.save(&coder, "flows/new.yaml", "transforms: {}\n").await;
    assert_eq!(refused.json()["message"], "Missing scope flow:write");
    let reader = User::factory().create().await?;
    desk.shop.grant(&reader, &["flow:read"], Environments::All).await?;
    desk.save(&reader, "steps/a.py", "x = 1\n").await.assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn undoing_code_needs_the_same_scope(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let (owner, analyst) = (&desk.shop.owner, desk.analyst().await?);
    let with_code = format!("{FLOW}{CODE}");
    let commit = async |path: &str, text: &str| {
        desk.save(owner, path, text).await.json()["commit"]
            .as_str()
            .unwrap()
            .to_owned()
    };
    commit(PATH, &with_code).await;
    let around = commit(PATH, &with_code.replace("SUM(amount)", "MAX(amount)")).await;
    let inside = commit(
        PATH,
        &with_code.replace("SUM(amount)", "MAX(amount)").replace("* 2", "* 3"),
    )
    .await;
    let step = commit("steps/a.py", "x = 1\n").await;
    let undo = async |user: &User, branch: &str, commit: &str| {
        desk.app
            .post(desk.shop.url("/reverts"))
            .acting_as(user)
            .json(json!({ "branch": branch, "commit": commit }))
            .await
    };
    undo(&analyst, "work", &step).await.assert_forbidden();
    undo(&analyst, "work", &inside).await.assert_forbidden();
    undo(&analyst, "work", &around)
        .await
        .assert_ok()
        .assert_fits("commit_revert");
    assert!(desk.shop.repository()?.text("work", PATH)?.0.contains("SUM(amount)"));
    undo(owner, "work", &step).await.assert_ok();
    assert_eq!(desk.hash("steps/a.py"), None);

    assert_eq!(undo(owner, MAIN, &around).await.json()["code"], "protected_branch");
    let first = desk.shop.repository()?.commit_id(MAIN)?;
    assert_eq!(undo(owner, "work", &first).await.json()["code"], "first_commit");

    Ok(())
}

#[laravel::test]
async fn an_upload_comes_and_goes(app: Application) -> laravel::Result<()> {
    let desk = Desk::open(app).await?;
    let upload = async |name: &str, content: &[u8]| {
        desk.app
            .post(desk.shop.url("/uploads"))
            .acting_as(&desk.shop.owner)
            .attach("file", Attachment::from_data(content.to_vec(), name))
            .await
    };
    let done = upload("more orders.csv", b"id\n1\n").await;
    done.assert_created().assert_fits("upload_create");
    assert_eq!(done.json()["name"], "more orders.csv");
    // The second one takes the place of the first.
    upload("more orders.csv", b"id\n1\n2\n").await.assert_created();
    // Larger than what a form may hold otherwise.
    upload("large.bin", &vec![7; 17 * 1024 * 1024]).await.assert_created();
    let listed = desk.get("/uploads").await;
    listed.assert_ok().assert_fits("upload_list");
    assert_eq!(
        listed.json()["files"],
        json!([
            { "name": "large.bin", "size": 17 * 1024 * 1024 },
            { "name": "more orders.csv", "size": 7 },
            { "name": "orders.csv", "size": crate::support::ORDERS.len() },
        ])
    );
    let left: Vec<_> = std::fs::read_dir(desk.shop.project.data_folder())?.collect();
    assert_eq!(left.len(), 1, "no draft is left: {left:?}");

    for name in [".env", "a;b", ".."] {
        let refused = upload(name, b"x").await;
        refused.assert_status(422);
        assert_eq!(refused.json()["code"], "invalid_path", "{name}");
    }

    desk.app
        .post(desk.shop.url("/uploads"))
        .acting_as(&desk.shop.owner)
        .json(json!({}))
        .await
        .assert_invalid(&["file"]);
    let delete = async |name: &str| {
        desk.app
            .delete(desk.shop.url(&format!("/uploads/{name}")))
            .acting_as(&desk.shop.owner)
            .await
    };
    delete("more%20orders.csv").await.assert_no_content();

    for name in ["more%20orders.csv", "..%2F..%2Fx", "nope"] {
        let missing = delete(name).await;
        missing.assert_not_found();
        assert_eq!(missing.json()["code"], "unknown_file");
    }

    assert_eq!(desk.get("/uploads").await.json()["files"].as_array().unwrap().len(), 2);
    desk.app
        .get(desk.shop.url("/uploads"))
        .acting_as(&desk.analyst().await?)
        .await
        .assert_forbidden();

    Ok(())
}
