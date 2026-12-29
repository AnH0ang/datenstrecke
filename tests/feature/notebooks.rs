use app::access::Environments;
use app::actions::notebooks::keep;
use app::models::{NotebookSession, SessionStatus, Token, User};
use app::services::notebooks::{Folder, Sessions};
use laravel::http::client;
use laravel::model::{create, update};
use laravel::process;
use laravel::str::Uuid;
use laravel::testing::prelude::*;
use laravel::{Application, task};

use crate::support::Shop;
use crate::support::contract::Fits;

const PATH: &str = "notebooks/explore.py";

/// A shop with a branch, and an empty notebook on it.
async fn shop(app: &Application) -> laravel::Result<Shop> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", "main")?;
    app.post(shop.url("/notebooks"))
        .acting_as(&shop.owner)
        .json(json!({ "branch": "work", "name": "explore" }))
        .await
        .assert_created()
        .assert_fits("notebook_create");

    Ok(shop)
}

async fn session(shop: &Shop, owner: &User, environment: &str) -> laravel::Result<NotebookSession> {
    let session = create!(NotebookSession {
        project_id: shop.project.id,
        environment,
        path: PATH,
        owner_id: owner.id,
        status: SessionStatus::Running,
        address: "worker:2718",
    })
    .await?;

    found(&session).await
}

async fn found(session: &NotebookSession) -> laravel::Result<NotebookSession> {
    NotebookSession::query()
        .with((NotebookSession::project, NotebookSession::owner))
        .find_or_fail(session.id)
        .await
}

/// Waits for what happens in the background.
async fn until(app: &Application, shop: &Shop, id: &str, status: &str) -> laravel::Result<serde_json::Value> {
    let address = shop.url(&format!("/notebook-sessions/{id}?env=work"));

    for _ in 0..600 {
        let found = app.get(&address).acting_as(&shop.owner).await;
        found.assert_ok().assert_fits("notebook_session_get");

        if found.json()["status"] == status {
            return Ok(found.json());
        }

        assert_ne!(found.json()["status"], "failed", "{}", found.json()["error"]);
        task::sleep(100.milliseconds()).await;
    }

    panic!("the session did not become {status}");
}

#[laravel::test]
async fn a_notebook_is_a_file_of_the_branch(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let create = async |body| app.post(shop.url("/notebooks")).acting_as(&shop.owner).json(body).await;
    create(json!({ "branch": "work", "name": "sums", "dataset": "totals" }))
        .await
        .assert_created();
    let (text, _) = shop.repository()?.text("work", "notebooks/sums.py")?;
    assert!(
        text.contains("def _(ds):\n    ds.dataset(\"totals\").collect()\n"),
        "{text}"
    );

    let again = create(json!({ "branch": "work", "name": "sums" })).await;
    again.assert_status(409);
    assert_eq!(again.json()["code"], "stale_file");
    let protected = create(json!({ "branch": "main", "name": "sums" })).await;
    protected.assert_status(422);
    assert_eq!(protected.json()["code"], "protected_branch");
    create(json!({ "branch": "work", "name": "../sums" }))
        .await
        .assert_invalid(&["name"]);

    let session = session(&shop, &shop.owner, "work").await?;
    let ended = self::session(&shop, &shop.owner, "work").await?;
    update!(NotebookSession::query().filter(NotebookSession::id.eq(ended.id)) { status: SessionStatus::Stopped })
        .await?;
    let get = async |environment: &str| {
        let address = shop.url(&format!("/notebooks?env={environment}"));
        app.get(&address).acting_as(&shop.owner).await
    };
    let listed = get("work").await;
    listed.assert_ok().assert_fits("notebook_list");
    assert_eq!(
        (
            &listed.json()["notebooks"][0]["path"],
            &listed.json()["notebooks"][1]["path"]
        ),
        (&json!(PATH), &json!("notebooks/sums.py"))
    );
    assert_eq!(listed.json()["sessions"].as_array().unwrap().len(), 1);
    assert_eq!(listed.json()["sessions"][0]["id"], session.id.to_string());
    assert_eq!(get("prod").await.json(), json!({ "notebooks": [], "sessions": [] }));

    Ok(())
}

/// With a real marimo, because its command line changes with its versions.
#[laravel::test]
async fn a_session_ends_with_a_commit(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let start = async || {
        app.post(shop.url("/notebook-sessions?env=work"))
            .acting_as(&shop.owner)
            .json(json!({ "path": PATH }))
            .await
    };
    let started = start().await;
    started.assert_created().assert_fits("notebook_session_start");
    let id = started.json()["id"].as_str().unwrap().to_owned();
    // A person has one session per notebook.
    assert_eq!(start().await.json()["id"], id);

    until(&app, &shop, &id, "running").await?;
    let session = NotebookSession::query().find_or_fail(id.parse::<Uuid>()?).await?;
    let page = client::get(format!("http://{}{}", session.address, session.url())).await?;
    assert!(page.text().contains("marimo"), "{}", page.text());
    let token = Token::query()
        .filter(Token::user_id.eq(shop.owner.id))
        .first_or_fail()
        .await?;
    assert!(
        !token
            .scopes
            .iter()
            .any(|scope| scope.contains("write") || scope.contains("run"))
    );

    // The process says that the session is alive.
    app.tick("watch-notebooks").await?;
    assert!(
        NotebookSession::query()
            .find_or_fail(session.id)
            .await?
            .seen_at
            .is_some()
    );

    let file = Folder::of(session.id)?.path().join(PATH);
    let text = std::fs::read_to_string(&file)? + "# mine\n";
    std::fs::write(&file, &text)?;
    let address = shop.url(&format!("/notebook-sessions/{id}?env=work"));
    let stopped = app.delete(&address).acting_as(&shop.owner).await;
    stopped.assert_ok().assert_fits("notebook_session_stop");

    let ended = until(&app, &shop, &id, "stopped").await?;
    assert_eq!(
        (&ended["error"], &ended["commit"]),
        (&json!(""), &json!(shop.repository()?.commit_id("work")?))
    );
    assert_eq!(shop.repository()?.text("work", PATH)?.0, text);
    assert_eq!(shop.repository()?.commit("work")?.author, shop.owner.name);
    assert_eq!(Token::query().count().await?, 0);
    let late = app.delete(&address).acting_as(&shop.owner).await;
    assert_eq!(
        (late.status().as_u16(), &late.json()["code"]),
        (422, &json!("session_ended"))
    );

    Ok(())
}

#[laravel::test]
async fn only_the_owner_gets_through_the_gate(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let session = session(&shop, &shop.owner, "work").await?;
    let other = User::factory().create().await?;
    shop.admit(&other).await?;
    let ask = async |uri: String, user: &User| {
        app.get("/api/v1/gates/notebook")
            .header("x-forwarded-uri", uri)
            .acting_as(user)
            .await
    };

    for rest in ["", "/", "/api/status", "?file=x"] {
        let opened = ask(format!("/notebooks/{}{rest}", session.id), &shop.owner).await;
        opened
            .assert_ok()
            .assert_fits("gate_notebook")
            .assert_header("x-upstream", "worker:2718");
    }

    ask(format!("/notebooks/{}x", session.id), &shop.owner)
        .await
        .assert_forbidden();
    ask("/elsewhere".to_owned(), &shop.owner).await.assert_forbidden();
    ask(session.url(), &other).await.assert_forbidden();
    app.get("/api/v1/gates/notebook").await.assert_status(401);
    // Nobody sees what somebody else has open, and nobody stops it.
    app.get(shop.url(&format!("/notebook-sessions/{}?env=work", session.id)))
        .acting_as(&other)
        .await
        .assert_not_found();

    // One that still starts has no address, and one that has ended has none any more.
    update!(NotebookSession::query().filter(NotebookSession::id.eq(session.id)) { address: "" }).await?;
    ask(session.url(), &shop.owner).await.assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn a_session_that_cannot_start_does_not_block_the_next(app: Application) -> laravel::Result<()> {
    // It ends at once and has written one line.
    let processes = process::fake().with("*marimo*", "No module named marimo\n");
    let shop = shop(&app).await?;
    let start = async || {
        app.post(shop.url("/notebook-sessions?env=work"))
            .acting_as(&shop.owner)
            .json(json!({ "path": PATH }))
            .await
            .json()["id"]
            .clone()
    };
    let first = start().await;

    for _ in 0..100 {
        if NotebookSession::query().first_or_fail().await?.ended_at.is_some() {
            break;
        }

        task::sleep(50.milliseconds()).await;
    }

    let failed = NotebookSession::query().first_or_fail().await?;
    assert_eq!(
        (failed.status, failed.error.as_str()),
        (SessionStatus::Failed, "No module named marimo")
    );
    assert!(!Folder::of(failed.id)?.path().exists());
    assert_ne!(start().await, first);

    // The code of a project gets nothing of the server's own environment.
    let slug = shop.project.slug.clone();
    processes.assert_ran_where(move |process| {
        let has = |name: &str, value: &str| process.env(name).is_some_and(|found| found == value);

        !process.inherits_env()
            && has("DATENSTRECKE_URL", "http://127.0.0.1:8000")
            && has("DATENSTRECKE_PROJECT", &slug)
            && has("DATENSTRECKE_ENV", "work")
            && process.env("DATENSTRECKE_TOKEN").is_some()
    });

    let missing = app
        .post(shop.url("/notebook-sessions?env=work"))
        .acting_as(&shop.owner)
        .json(json!({ "path": "notebooks/nothing.py" }))
        .await;
    assert_eq!(missing.json()["code"], "unknown_file");

    Ok(())
}

fn with_a_runtime() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_RUNTIME_URL", "http://runtime:8000")
        .create()
}

#[laravel::test(app = with_a_runtime)]
async fn another_process_has_the_editors(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let start = async || {
        app.post(shop.url("/notebook-sessions?env=work"))
            .acting_as(&shop.owner)
            .json(json!({ "path": PATH }))
            .await
    };
    let offline = client::fake().with("*", client::failed_connection());
    let refused = start().await;
    refused.assert_status(503);
    assert_eq!(refused.json()["code"], "runtime_offline");
    assert_eq!(
        NotebookSession::query().first_or_fail().await?.status,
        SessionStatus::Failed
    );
    drop(offline);

    let runtime = client::fake().with("runtime:8000/runtime/notebooks", 204);
    start().await.assert_created();
    let sent = std::sync::Mutex::new(String::new());
    runtime.assert_sent(|request| {
        *sent.lock().unwrap() = String::from_utf8_lossy(request.body()).into_owned();

        request.url() == "http://runtime:8000/runtime/notebooks"
    });
    let sent = sent.into_inner().unwrap();

    // This is what the other process does with it.
    let _marimo = process::fake();
    let receive = async |body: String| {
        app.post("/runtime/notebooks")
            .header("content-type", "text/plain")
            .body(body)
            .await
    };
    receive("made up".to_owned()).await.assert_forbidden();
    receive(sent.clone()).await.assert_status(204);
    app.travel(2.minutes());
    receive(sent).await.assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn sessions_without_a_process_are_ended(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let mine = session(&shop, &shop.owner, "work").await?;
    let kept = session(&shop, &shop.owner, "work").await?;
    let lost = session(&shop, &shop.owner, "work").await?;
    let stop = app.resolve::<Sessions>().await.open(mine.id).expect("it is new");
    let folder = Folder::of(kept.id)?;
    folder.fill(&shop.repository()?, &shop.repository()?.commit_id("work")?)?;
    std::fs::write(folder.path().join(PATH), "# mine\n")?;

    app.travel(1.minutes());
    app.tick("watch-notebooks").await?;
    app.tick("bury-notebooks").await?;
    let status =
        async |session: &NotebookSession| found(session).await.map(|found| (found.status, found.error.clone()));
    assert_eq!(status(&mine).await?.0, SessionStatus::Running);
    // Its files were still there.
    assert_eq!(status(&kept).await?, (SessionStatus::Stopped, String::new()));
    assert_eq!(shop.repository()?.text("work", PATH)?.0, "# mine\n");
    assert!(!folder.path().exists());
    // The process that had this one can still come back.
    assert_eq!(status(&lost).await?.0, SessionStatus::Running);

    app.travel(2.minutes());
    app.tick("watch-notebooks").await?;
    app.tick("bury-notebooks").await?;
    assert_eq!(status(&mine).await?.0, SessionStatus::Running);
    assert_eq!(
        status(&lost).await?,
        (
            SessionStatus::Failed,
            "The server of this notebook has ended".to_owned()
        )
    );

    // Nobody works for that long.
    app.travel(12.hours());
    app.tick("watch-notebooks").await?;
    app.tick("bury-notebooks").await?;
    task::timeout(1.seconds(), stop.notified()).await?;

    Ok(())
}

#[laravel::test]
async fn changes_go_on_top_of_what_the_branch_holds(app: Application) -> laravel::Result<()> {
    let shop = shop(&app).await?;
    let repository = shop.repository()?;
    let (text, _) = repository.text("work", PATH)?;
    let base = repository.commit_id("work")?;
    // A session that began with the first version of the notebook.
    let edited = async |owner: &User, environment: &str, line: &str| -> laravel::Result<(String, String)> {
        let session = session(&shop, owner, environment).await?;
        let folder = Folder::of(session.id)?;
        folder.fill(&shop.repository()?, &base)?;
        std::fs::write(folder.path().join(PATH), text.clone() + line)?;
        std::fs::create_dir(folder.path().join("notebooks/__marimo__"))?;
        std::fs::write(folder.path().join("notebooks/__marimo__/cache.py"), "")?;
        let kept = keep(&session, &folder).await;
        folder.remove()?;
        let id = session.id.to_string();

        Ok((
            id[id.len() - 6..].to_owned(),
            kept.unwrap_or_else(|error| error.to_string()),
        ))
    };

    assert_eq!(edited(&shop.owner, "work", "").await?.1, "", "nothing was changed");
    assert_eq!(repository.commit_id("work")?, base);
    let (_, commit) = edited(&shop.owner, "work", "# theirs\n").await?;
    assert_eq!(repository.commit_id("work")?, commit);
    assert_eq!(repository.commit("work")?.message, "Edit explore in a notebook session");

    let (id, _) = edited(&shop.owner, "work", "# mine\n").await?;
    assert!(repository.text("work", PATH)?.0.ends_with("# theirs\n"));
    let copy = format!("notebooks/explore_{id}.py");
    assert!(repository.text("work", &copy)?.0.ends_with("# mine\n"));

    let reader = User::factory().create().await?;
    shop.grant(&reader, &["notebook:run", "flow:read"], Environments::All)
        .await?;
    assert_eq!(edited(&reader, "work", "# no\n").await?.1, "The changes were not saved");
    assert_eq!(
        edited(&shop.owner, "prod", "# no\n").await?.1,
        "The changes were not saved"
    );

    Ok(())
}

/// The tests of production need no database, and Laravel would not empty one there.
fn in_production() -> Application {
    app::configure()
        .for_testing(env!("CARGO_MANIFEST_DIR"))
        .with_envs([("APP_ENV", "production"), ("APP_URL", "https://studio.example.com")])
        .with_env("DATENSTRECKE_RUNTIME_HOST", "runtime")
        .create()
}

/// Laravel refuses requests for a host that is not its own.
#[laravel::test(app = in_production)]
async fn a_server_answers_the_other_processes_of_the_installation(app: Application) {
    for (host, status) in [
        ("studio.example.com", 200),
        ("127.0.0.1:8000", 200),
        ("runtime:8000", 200),
        ("elsewhere.example.org", 400),
    ] {
        app.get("/api/v1/schema/flow.json")
            .header("host", host)
            .await
            .assert_status(status);
    }
}
