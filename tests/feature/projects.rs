use app::access::{Environments, PROD};
use app::actions::branches;
use app::actions::projects::{self, NewProject, Origin};
use app::config::Paths;
use app::models::{
    CheckResult, Connection, MergeRequest, Pointer, Project, Role, RoleBinding, Run, Snapshot, Trigger, User,
};
use app::services::blocking;
use app::services::engine::{self, Question};
use app::services::git::{MAIN, Repository};
use app::support::Problem;
use datenstrecke_engine::{check, templates};
use laravel::model::{create, update};
use laravel::testing::prelude::*;

use crate::support::contract::Fits;
use crate::support::{FLOW, Shop};

/// Nothing answers here.
const NOWHERE: &str = "https://127.0.0.1:1/shop.git";

/// Somebody who may create projects.
async fn founder(app: &Application) -> laravel::Result<User> {
    app.seed(app::seeders::database).await;
    let user = User::factory().create().await?;
    let role = Role::query()
        .filter(Role::name.eq("project-creator"))
        .first_or_fail()
        .await?;
    create!(RoleBinding {
        role_id: role.id,
        user_id: Some(user.id),
        environments: Environments::All
    })
    .await?;

    Ok(user)
}

fn repository_exists(slug: &str) -> bool {
    laravel::config()
        .section::<Paths>()
        .repositories
        .join(format!("{slug}.git"))
        .exists()
}

#[laravel::test]
async fn files_of_an_earlier_project_are_kept(app: Application) -> laravel::Result<()> {
    let founder = founder(&app).await?;
    let folder = laravel::config().section::<Paths>().repositories.clone();
    std::fs::create_dir_all(folder.join("second.git"))?;
    std::fs::write(folder.join("second.git/HEAD"), "of somebody else")?;
    app.post("/api/v1/projects")
        .acting_as(&founder)
        .json(json!({ "slug": "second" }))
        .await
        .assert_created();

    // They have another name now, with the time in it.
    let kept = std::fs::read_dir(&folder)?
        .flatten()
        .find(|entry| {
            let name = entry.file_name();
            name != "second.git" && name.to_string_lossy().starts_with("second.")
        })
        .expect("nothing is deleted");
    assert_eq!(std::fs::read_to_string(kept.path().join("HEAD"))?, "of somebody else");

    Ok(())
}

#[laravel::test]
async fn a_project_is_made_changed_and_deleted(app: Application) -> laravel::Result<()> {
    let founder = founder(&app).await?;
    let made = app
        .post("/api/v1/projects")
        .acting_as(&founder)
        .json(json!({ "slug": "life", "description": "" }))
        .await;
    made.assert_created().assert_fits("project_create");
    let shown = app.get("/api/v1/projects/life").acting_as(&founder).await;
    shown.assert_ok().assert_fits("project_get");
    assert_eq!(shown.json(), made.json());

    // The name is taken now, and others are no names.
    for slug in ["life", "Life", "1st", "a b", "../life", ""] {
        app.post("/api/v1/projects")
            .acting_as(&founder)
            .json(json!({ "slug": slug }))
            .await
            .assert_status(422)
            .assert_invalid(&["slug"]);
    }

    app.post("/api/v1/projects")
        .acting_as(&founder)
        .json(json!({ "slug": "other", "template": "nothing" }))
        .await
        .assert_invalid(&["template"]);

    let changed = app
        .patch("/api/v1/projects/life")
        .acting_as(&founder)
        .json(json!({ "keep_days": 30, "remote_url": "", "remote_token": "secret" }))
        .await;
    changed.assert_ok().assert_fits("project_update");
    assert_eq!(
        (&changed.json()["keep_days"], &changed.json()["keep_snapshots"]),
        (&json!(30), &json!(5))
    );
    let refused = app
        .patch("/api/v1/projects/life")
        .acting_as(&founder)
        .json(json!({ "remote_url": "file:///etc" }))
        .await;
    assert_eq!(refused.json()["code"], "remote_url");
    app.patch("/api/v1/projects/life")
        .acting_as(&founder)
        .json(json!({ "keep_days": -1, "keep_snapshots": 0 }))
        .await
        .assert_invalid(&["keep_days", "keep_snapshots"]);
    // The token stays with its host, and no other one gets to see it.
    let moves = [
        (json!({ "remote_url": "" }), Some("secret")),
        (
            json!({ "remote_url": "https://git.example.com/a/one.git", "remote_token": "new" }),
            Some("new"),
        ),
        (
            json!({ "remote_url": "https://git.example.com/b/two.git" }),
            Some("new"),
        ),
        (json!({ "remote_url": "https://elsewhere.example.com/b/two.git" }), None),
    ];

    for (body, token) in moves {
        app.patch("/api/v1/projects/life")
            .acting_as(&founder)
            .json(body)
            .await
            .assert_ok();
        assert_eq!(life().await?.remote_token.as_deref().map(String::as_str), token);
    }

    let project = life().await?;

    app.delete("/api/v1/projects/life")
        .acting_as(&founder)
        .json(json!({ "confirm": "live" }))
        .await
        .assert_invalid(&["confirm"]);
    app.delete("/api/v1/projects/life")
        .acting_as(&founder)
        .json(json!({ "confirm": "life" }))
        .await
        .assert_no_content();
    assert!(!repository_exists("life"));
    assert!(!project.data_folder().exists());
    // Its accounts go with it, and nobody holds a role in it.
    assert_eq!(
        User::query()
            .filter(User::project_id.eq(Some(project.id)))
            .count()
            .await?,
        0
    );
    app.get("/api/v1/projects/life")
        .acting_as(&founder)
        .await
        .assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn only_who_may_creates_projects(app: Application) -> laravel::Result<()> {
    app.get("/api/v1/projects").await.assert_status(401);
    app.post("/api/v1/projects")
        .acting_as(&User::factory().create().await?)
        .json(json!({ "slug": "mine" }))
        .await
        .assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn nothing_stays_of_a_project_that_cannot_be_made(app: Application) -> laravel::Result<()> {
    let founder = founder(&app).await?;
    let make = async |url: &str| {
        app.post("/api/v1/projects")
            .acting_as(&founder)
            .json(json!({ "slug": "halfway", "remote_url": url, "remote_token": "secret" }))
            .await
    };

    for url in [
        "file:///etc",
        "/tmp/x",
        "http://host/x",
        "https://user:pw@host/x",
        "ssh://host/x",
        "https://",
    ] {
        let refused = make(url).await;
        refused.assert_status(422);
        assert_eq!(refused.json()["code"], "remote_url", "{url}");
    }

    let refused = make(NOWHERE).await;
    refused.assert_status(422);
    assert_eq!(refused.json()["code"], "clone_failed");
    assert_eq!(Project::query().filter(Project::slug.eq("halfway")).count().await?, 0);
    assert_eq!(User::query().filter(User::built_in.eq(true)).count().await?, 0);
    assert!(!repository_exists("halfway"));

    Ok(())
}

#[laravel::test]
async fn an_example_is_ready_to_build(app: Application) -> laravel::Result<()> {
    let founder = founder(&app).await?;

    for name in ["churn", "bikeshare"] {
        let wanted = NewProject {
            slug: format!("my-{name}"),
            description: "Mine: \"all\" of it".to_owned(),
            origin: Origin::Template(templates::find(name).unwrap()),
        };
        let project = wanted.create(&founder).await?;
        assert_eq!(project.description, "Mine: \"all\" of it");
        assert!(
            Trigger::query()
                .filter(Trigger::project_id.eq(project.id))
                .count()
                .await?
                >= 2
        );
        assert!(
            Connection::query()
                .filter(Connection::project_id.eq(project.id))
                .count()
                .await?
                >= 2
        );
        branches::create(&project, "work", MAIN).await?;

        for environment in [PROD, "work"] {
            // This reads the schema of every source, so it goes through each connection and the uploads.
            let situation = project.situation(environment).await?;
            let (checked, plan) = blocking(move || {
                let everything = Question::Plan {
                    targets: Vec::new(),
                    force: false,
                };

                Ok((
                    check::project(&situation.workspace()?, false),
                    engine::ask(&situation, &everything)?.value,
                ))
            })
            .await?;
            assert_eq!(checked.diagnostics, [], "{name} in {environment}");
            let steps = plan["steps"].as_array().unwrap();
            assert!(steps.iter().any(|step| step["action"] == "build"));
        }
    }

    Ok(())
}

#[laravel::test]
async fn projects_are_listed_with_their_health(app: Application) -> laravel::Result<()> {
    let checked = FLOW.replace("unique: [customer]", "expr: spent > 100");
    let (healthy, broken) = (Shop::open().await?, Shop::with(&checked).await?);
    let waiting = Shop::with(&FLOW.replace("unique: [customer]", "approval: prod")).await?;
    let reader = User::factory().create().await?;

    for shop in [&healthy, &broken, &waiting] {
        shop.build(PROD).await?;
        // Only the newest build of a dataset counts.
        shop.build(PROD).await?;
        shop.grant(&reader, &["project:read", "run:read"], Environments::All)
            .await?;
    }

    let secret = Shop::open().await?;
    let listed = app.get("/api/v1/projects").acting_as(&reader).await;
    listed.assert_ok().assert_fits("project_list");
    let projects = listed.json()["projects"].as_array().unwrap().clone();
    assert_eq!(projects.len(), 3);
    let health = |shop: &Shop| {
        let found = projects
            .iter()
            .find(|project| project["slug"] == shop.project.slug)
            .unwrap();
        let health = &found["health"];

        (
            health["last_run"]["status"].as_str().unwrap().to_owned(),
            health["failing_checks"].clone(),
            health["waiting"].clone(),
        )
    };
    assert_eq!(health(&healthy), ("succeeded".to_owned(), json!(0), json!(0)));
    assert_eq!(health(&broken), ("failed".to_owned(), json!(1), json!(0)));
    assert_eq!(health(&waiting).0, "running");
    assert!(health(&waiting).2.as_i64().unwrap() >= 1);

    let one = app.get(broken.url("/health?env=prod")).acting_as(&reader).await;
    one.assert_ok().assert_fits("health_get");
    assert_eq!(one.json()["failing_checks"], 1);
    let other = app.get(broken.url("/health?env=work")).acting_as(&reader).await;
    assert_eq!(
        other.json(),
        json!({ "last_run": null, "failing_checks": 0, "waiting": 0 })
    );
    app.get(secret.url("")).acting_as(&reader).await.assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn a_project_takes_its_runs_and_snapshots_along(_app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    shop.build(PROD).await?;
    shop.build("work").await?;
    branches::request(&shop.project, "work", "Title", "", &shop.owner).await?;
    let id = shop.project.id;
    let store = std::path::Path::new(&laravel::config().section::<Paths>().store).join(&shop.project.slug);
    assert!(store.exists());
    assert!(Pointer::query().filter(Pointer::project_id.eq(id)).count().await? > 0);

    projects::delete(shop.project.clone()).await?;
    assert_eq!(Run::query().filter(Run::project_id.eq(id)).count().await?, 0);
    assert_eq!(Snapshot::query().filter(Snapshot::project_id.eq(id)).count().await?, 0);
    assert_eq!(
        CheckResult::query()
            .filter(CheckResult::project_id.eq(id))
            .count()
            .await?,
        0
    );
    assert_eq!(
        MergeRequest::query()
            .filter(MergeRequest::project_id.eq(id))
            .count()
            .await?,
        0
    );
    assert!(!store.exists());
    assert!(!repository_exists(&shop.project.slug));

    Ok(())
}

#[laravel::test]
async fn a_failed_push_is_shown_and_the_next_one_clears_it(app: Application) -> laravel::Result<()> {
    let mut shop = Shop::open().await?;
    shop.repository()?.create_branch("work", MAIN)?;
    let sync = async |shop: &Shop| app.post(shop.url("/sync")).acting_as(&shop.owner).await;
    // Without a git host there is nothing to do.
    let alone = sync(&shop).await;
    alone.assert_ok().assert_fits("project_sync");
    assert_eq!(alone.json()["remote_synced_at"], json!(null));

    let project = &mut shop.project;
    update!(project { remote_url: NOWHERE }).await?;
    let failed = sync(&shop).await;
    failed.assert_ok().assert_fits("project_sync");
    assert_ne!(failed.json()["remote_error"], "");
    assert_eq!(failed.json()["remote_synced_at"], json!(null));

    // The API takes only addresses on the network. A folder does what a git host does.
    let host = tempfile::tempdir()?;
    Repository::create("push-target")?;
    let target = laravel::config()
        .section::<Paths>()
        .repositories
        .join("push-target.git");
    let address = host.path().join("shop.git");
    std::fs::rename(target, &address)?;
    let project = &mut shop.project;
    update!(project {
        remote_url: address.to_string_lossy().into_owned()
    })
    .await?;
    let done = sync(&shop).await;
    done.assert_ok().assert_fits("project_sync");
    assert_eq!(done.json()["remote_error"], "");
    assert!(done.json()["remote_synced_at"].is_string());

    let copy = Repository::clone_from("push-copy", &address.to_string_lossy(), None)?;
    assert_eq!(copy.commit_id(MAIN)?, shop.repository()?.commit_id(MAIN)?);
    Repository::delete("push-copy")?;

    Ok(())
}

#[laravel::test]
async fn the_environments_of_the_templates_are_installed_beforehand(app: Application) {
    // The tests have one Python for every project, so this installs nothing.
    app.command("environments:warm")
        .await
        .assert_successful()
        .assert_error_output_contains("The environment of bikeshare is ready.");
}

#[laravel::test]
async fn whoever_is_second_gets_no_project_and_breaks_none(app: Application) -> laravel::Result<()> {
    let founder = founder(&app).await?;
    let wanted = || NewProject {
        slug: "twice".to_owned(),
        description: String::new(),
        origin: Origin::Template(templates::find("empty").unwrap()),
    };
    wanted().create(&founder).await?;
    // Two requests at the same time both pass the validation.
    let late = wanted().create(&founder).await.err().unwrap();
    assert_eq!(late.downcast_ref::<Problem>().unwrap().reason().code, "slug_taken");
    assert!(repository_exists("twice"));

    Ok(())
}

async fn life() -> laravel::Result<Project> {
    Project::query().filter(Project::slug.eq("life")).first_or_fail().await
}
