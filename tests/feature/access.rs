use app::access::{Environments, PRESETS};
use app::actions::access::administrate;
use app::actions::accounts;
use app::models::{AuditEntry, Group, Outcome, Role, RoleBinding, User};
use app::seeders;
use laravel::model::{create, update};
use laravel::testing::prelude::*;

use crate::support::Shop;
use crate::support::contract::Fits;

async fn role(name: &str) -> laravel::Result<Role> {
    Role::query().filter(Role::name.eq(name)).first_or_fail().await
}

/// A shop with the preset roles, and somebody who administers the instance.
async fn open(app: &Application) -> laravel::Result<(Shop, User)> {
    app.seed(seeders::database).await;
    let boss = User::factory().create().await?;
    administrate(&boss).await?;

    Ok((Shop::open().await?, boss))
}

/// An identity provider makes an address enough.
fn with_provider() -> Application {
    app::testing::configure()
        .with_envs([("GITHUB_CLIENT_ID", "id"), ("GITHUB_CLIENT_SECRET", "secret")])
        .create()
}

fn with_passwords() -> Application {
    app::testing::configure()
        .with_env("DATENSTRECKE_PASSWORD_SIGN_IN", "true")
        .create()
}

#[laravel::test]
async fn a_member_is_added_listed_and_removed(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let person = User::factory().create().await?;
    let viewer = role("viewer").await?;
    let ask = || {
        app.post(shop.url("/members")).acting_as(&shop.owner).json(json!({
            "kind": "person", "principal": person.address(), "role": viewer.id
        }))
    };
    let added = ask().await;
    added.assert_created().assert_fits("member_create").assert_json(json!({
        "name": person.name, "email": person.address(), "role": "viewer", "environments": "all", "kind": "person"
    }));
    // The same role twice stays one.
    assert_eq!(ask().await.json()["id"], added.json()["id"]);

    let listed = app.get(shop.url("/members")).acting_as(&shop.owner).await;
    listed.assert_ok().assert_fits("member_list");
    let listed = listed.json();
    assert!(listed["bindings"].as_array().unwrap().contains(&added.json()));
    let offered: Vec<_> = listed["roles"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|role| role["preset"] == true)
        .map(|role| role["name"].as_str().unwrap())
        .collect();
    assert_eq!(offered, ["viewer", "analyst", "developer", "operator", "admin"]);

    let address = shop.url(&format!("/members/{}", added.json()["id"].as_str().unwrap()));
    // Somebody of another project cannot reach it.
    let other = Shop::open().await?;
    app.delete(address.replace(&shop.project.slug, &other.project.slug))
        .acting_as(&other.owner)
        .await
        .assert_not_found();
    app.delete(&address).acting_as(&shop.owner).await.assert_no_content();
    app.delete(&address).acting_as(&shop.owner).await.assert_not_found();

    Ok(())
}

#[laravel::test]
async fn everybody_who_can_get_a_role_is_listed(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let gone = create!(User::factory() { active: false }).await?;
    Group::named("ml").await?;
    accounts::create_service_account(&shop.project, "ci").await?;
    accounts::create_service_account(&Shop::open().await?.project, "elsewhere").await?;
    let listed = app.get(shop.url("/members")).acting_as(&shop.owner).await.json();
    let found: Vec<_> = listed["principals"]
        .as_array()
        .unwrap()
        .iter()
        .map(|one| (one["kind"].as_str().unwrap(), one["name"].as_str().unwrap()))
        .collect();

    assert_eq!(found[found.len() - 2..], [("group", "ml"), ("service", "ci")]);
    assert!(found.contains(&("person", shop.owner.label())));
    assert!(!found.contains(&("person", gone.label())));

    Ok(())
}

#[laravel::test]
async fn a_caller_grants_only_what_the_caller_holds(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let (lead, person) = (User::factory().create().await?, User::factory().create().await?);
    let admin = role("admin").await?;
    create!(RoleBinding {
        role_id: admin.id,
        user_id: Some(lead.id),
        project_id: Some(shop.project.id),
        environments: Environments::Dev
    })
    .await?;
    let ask = |role: &Role, environments: &str| {
        app.post(shop.url("/members")).acting_as(&lead).json(json!({
            "kind": "person", "principal": person.id, "role": role.id, "environments": environments
        }))
    };
    let viewer = role("viewer").await?;

    ask(&viewer, "all")
        .await
        .assert_unprocessable()
        .assert_json_path("code", "grant_ceiling");
    ask(&viewer, "prod").await.assert_json_path("code", "grant_ceiling");
    ask(&viewer, "dev").await.assert_created();
    ask(&role("instance-admin").await?, "dev")
        .await
        .assert_json_path("code", "grant_ceiling");

    // Whoever holds everything here still gives no role of the instance away.
    app.post(shop.url("/members"))
        .acting_as(&shop.owner)
        .json(json!({ "kind": "person", "principal": person.id, "role": role("instance-admin").await?.id }))
        .await
        .assert_unprocessable()
        .assert_json(json!({ "code": "instance_role", "message": "instance-admin is a role of the instance" }));

    Ok(())
}

#[laravel::test]
async fn the_role_of_the_triggers_is_not_given_away(app: Application) -> laravel::Result<()> {
    let (shop, boss) = open(&app).await?;
    let trigger = role("trigger").await?;
    let account = accounts::create_service_account(&shop.project, "trigger").await?;
    let binding = create!(RoleBinding {
        role_id: trigger.id,
        user_id: Some(account.id),
        project_id: Some(shop.project.id),
        environments: Environments::All
    })
    .await?;
    let gift = json!({ "kind": "person", "principal": boss.id, "role": trigger.id });

    app.post(shop.url("/members"))
        .acting_as(&boss)
        .json(gift.clone())
        .await
        .assert_not_found();
    app.post("/api/v1/instance/members")
        .acting_as(&boss)
        .json(gift)
        .await
        .assert_not_found();
    app.delete(shop.url(&format!("/members/{}", binding.id)))
        .acting_as(&boss)
        .await
        .assert_not_found();
    app.get(shop.url("/members"))
        .acting_as(&boss)
        .await
        .assert_json_missing(json!({ "role": "trigger" }));
    app.get("/api/v1/roles")
        .acting_as(&boss)
        .await
        .assert_json_missing(json!({ "name": "trigger" }));

    Ok(())
}

#[laravel::test]
async fn ids_have_to_exist_and_to_match(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let viewer = role("viewer").await?;
    let foreign = accounts::create_service_account(&Shop::open().await?.project, "ci").await?;
    let own = accounts::create_service_account(&shop.project, "ci").await?;
    let person = User::factory().create().await?;
    let ask = async |kind: &str, principal: &str| {
        app.post(shop.url("/members"))
            .acting_as(&shop.owner)
            .json(json!({ "kind": kind, "principal": principal, "role": viewer.id }))
            .await
            .status()
            .as_u16()
    };

    assert_eq!(ask("service", &person.id.to_string()).await, 404);
    assert_eq!(ask("person", &own.id.to_string()).await, 404);
    // An account of a machine stays in its project.
    assert_eq!(ask("service", &foreign.id.to_string()).await, 404);
    assert_eq!(ask("service", &own.id.to_string()).await, 201);
    assert_eq!(ask("person", "pat").await, 404);
    assert_eq!(ask("group", &"x".repeat(151)).await, 422);
    assert_eq!(ask("robot", "x").await, 422);

    Ok(())
}

#[laravel::test(app = with_provider)]
async fn an_address_is_enough_next_to_a_provider(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let ask = async |role: Role, kind: &str, principal: &str| {
        app.post(shop.url("/members"))
            .acting_as(&shop.owner)
            .json(json!({ "kind": kind, "principal": principal, "role": role.id }))
            .await
    };

    // A role that is refused leaves no account and no group behind.
    let refused = ask(role("project-creator").await?, "person", "new@example.com").await;
    refused.assert_json_path("code", "instance_role");
    ask(role("project-creator").await?, "group", "data-science").await;
    assert!(
        User::first_where(User::email.eq(Some("new@example.com".to_owned())))
            .await?
            .is_none()
    );
    assert_eq!(Group::query().count().await?, 0);

    let added = ask(role("viewer").await?, "person", "New@example.com").await;
    added
        .assert_created()
        .assert_json(json!({ "email": "new@example.com", "name": "new@example.com" }));
    let group = ask(role("viewer").await?, "group", "data-science").await;
    group
        .assert_created()
        .assert_fits("member_create")
        .assert_json(json!({ "kind": "group", "name": "data-science", "email": "" }));
    ask(role("viewer").await?, "person", "no@address@at.all")
        .await
        .assert_unprocessable();

    Ok(())
}

#[laravel::test(app = with_passwords)]
async fn a_member_signs_up_first_where_there_is_no_provider(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    app.post(shop.url("/members"))
        .acting_as(&shop.owner)
        .json(json!({ "kind": "person", "principal": "new@example.com", "role": role("viewer").await?.id }))
        .await
        .assert_unprocessable()
        .assert_json(json!({
            "code": "unknown_person", "message": "new@example.com has no account. Ask them to sign up first"
        }));

    Ok(())
}

#[laravel::test]
async fn the_instance_keeps_an_administrator(app: Application) -> laravel::Result<()> {
    let (_, boss) = open(&app).await?;
    let mine = RoleBinding::query()
        .filter(RoleBinding::user_id.eq(Some(boss.id)))
        .first_or_fail()
        .await?;
    let leave = || {
        app.delete(format!("/api/v1/instance/members/{}", mine.id))
            .acting_as(&boss)
    };
    leave()
        .await
        .assert_unprocessable()
        .assert_json(json!({ "code": "last_admin", "message": "This is the last instance administrator" }));

    // Nobody is in this group, so nobody would administer the instance.
    let added = app
        .post("/api/v1/instance/members")
        .acting_as(&boss)
        .json(json!({ "kind": "group", "principal": "admins", "role": role("instance-admin").await?.id }))
        .await;
    added.assert_created().assert_fits("instance_member_create");
    leave().await.assert_json_path("code", "last_admin");
    app.get("/api/v1/instance/members")
        .acting_as(&boss)
        .await
        .assert_ok()
        .assert_fits("instance_member_list")
        .assert_json_count_at("bindings", 2);

    let mut second = User::factory().create().await?;
    second.groups().attach(&Group::named("admins").await?).await?;
    update!(second { active: false }).await?;
    leave().await.assert_json_path("code", "last_admin");
    update!(second { active: true }).await?;
    leave().await.assert_no_content();
    // Now it is the second one who has to stay.
    let refused = accounts::deactivate(&mut second).await;
    assert_eq!(
        refused.unwrap_err().to_string(),
        "This is the last instance administrator"
    );
    app.get("/api/v1/instance/members")
        .acting_as(&boss)
        .await
        .assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn a_custom_role_is_made_changed_and_deleted(app: Application) -> laravel::Result<()> {
    let (shop, boss) = open(&app).await?;
    let body = |scopes: &[&str]| json!({ "name": "lead", "description": "", "scopes": scopes });
    let made = app
        .post("/api/v1/roles")
        .acting_as(&boss)
        .json(body(&["flow:read"]))
        .await;
    made.assert_created()
        .assert_fits("role_create")
        .assert_json(json!({ "preset": false, "instance": false }));
    let address = format!("/api/v1/roles/{}", made.json()["id"].as_str().unwrap());
    app.post("/api/v1/roles")
        .acting_as(&boss)
        .json(body(&["flow:read"]))
        .await
        .assert_invalid(&["name"]);
    app.post("/api/v1/roles")
        .acting_as(&boss)
        .json(json!({ "name": "no spaces", "scopes": [""] }))
        .await
        .assert_invalid(&["name", "scopes.0"]);
    app.put(&address)
        .acting_as(&boss)
        .json(body(&["flow:*", "pool:write"]))
        .await
        .assert_ok()
        .assert_fits("role_update")
        .assert_json(json!({ "scopes": ["flow:*", "pool:write"], "instance": true }));
    app.put(&address)
        .acting_as(&boss)
        .json(body(&["flow:fly"]))
        .await
        .assert_json_path("code", "unknown_scope");
    app.get("/api/v1/roles")
        .acting_as(&shop.owner)
        .await
        .assert_ok()
        .assert_fits("role_list");

    let person = User::factory().create().await?;
    let lead = role("lead").await?;
    let held = create!(RoleBinding {
        role_id: lead.id,
        user_id: Some(person.id),
        environments: Environments::All
    })
    .await?;
    app.delete(&address)
        .acting_as(&boss)
        .await
        .assert_json_path("code", "role_in_use");
    held.delete().await?;
    app.delete(&address).acting_as(&boss).await.assert_no_content();

    Ok(())
}

#[laravel::test]
async fn preset_roles_stay_as_they_are(app: Application) -> laravel::Result<()> {
    let (_, boss) = open(&app).await?;
    let viewer = role("viewer").await?;
    let address = format!("/api/v1/roles/{}", viewer.id);
    app.put(&address)
        .acting_as(&boss)
        .json(json!({ "name": "viewer", "scopes": ["*"] }))
        .await
        .assert_json(json!({ "code": "preset_role", "message": "Preset roles cannot be edited" }));
    app.delete(&address)
        .acting_as(&boss)
        .await
        .assert_json(json!({ "code": "preset_role", "message": "Preset roles cannot be deleted" }));

    // They follow the version that runs.
    let mut viewer = viewer;
    update!(viewer {
        scopes: vec!["*".to_owned()]
    })
    .await?;
    app::actions::setup().await?;
    viewer.refresh().await?;
    assert_eq!(viewer.scopes.len(), 7);
    assert_eq!(
        Role::query().filter(Role::preset.eq(true)).count().await?,
        PRESETS.len() as u64
    );

    Ok(())
}

#[laravel::test]
async fn an_author_of_roles_puts_in_only_what_they_hold(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let author = User::factory().create().await?;
    let writer = create!(Role {
        name: "writer",
        scopes: vec!["role:write".to_owned(), "flow:read".to_owned()]
    })
    .await?;
    create!(RoleBinding {
        role_id: writer.id,
        user_id: Some(author.id),
        environments: Environments::All
    })
    .await?;
    // What somebody holds in a project does not count here, because the role can be used everywhere.
    shop.admit(&author).await?;
    let ask = |scopes: &[&str]| {
        app.post("/api/v1/roles")
            .acting_as(&author)
            .json(json!({ "name": "lead", "scopes": scopes }))
    };

    ask(&["flow:read", "flow:write"])
        .await
        .assert_json_path("code", "grant_ceiling");
    ask(&["*"]).await.assert_json_path("code", "grant_ceiling");
    ask(&["flow:read"]).await.assert_created();
    app.post("/api/v1/roles")
        .acting_as(&shop.owner)
        .json(json!({ "name": "other", "scopes": ["flow:read"] }))
        .await
        .assert_forbidden();

    Ok(())
}

#[laravel::test]
async fn scopes_are_listed_by_environment(app: Application) -> laravel::Result<()> {
    let (shop, _) = open(&app).await?;
    let person = User::factory().create().await?;
    create!(RoleBinding {
        role_id: role("analyst").await?.id,
        user_id: Some(person.id),
        project_id: Some(shop.project.id),
        environments: Environments::Dev
    })
    .await?;
    let has = |answer: &laravel::testing::TestResponse, side: &str, scope: &str| {
        answer.json()[side].as_array().unwrap().contains(&json!(scope))
    };
    let own = app.get(shop.url("/scopes")).acting_as(&person).await;
    own.assert_ok().assert_fits("scope_list");
    assert!(has(&own, "dev", "flow:run") && !has(&own, "prod", "flow:run"));
    assert!(has(&own, "prod", "flow:write"));

    let seen = app
        .get(shop.url(&format!("/principals/{}/scopes", person.id)))
        .acting_as(&shop.owner)
        .await;
    seen.assert_ok().assert_fits("principal_scope_list");
    assert_eq!(seen.json(), own.json());

    // Nobody learns whether there is a project that they have no role in.
    for project in [shop.project.slug.as_str(), "nowhere"] {
        app.get(format!("/api/v1/projects/{project}/scopes"))
            .acting_as(&User::factory().create().await?)
            .await
            .assert_exact_json(json!({ "prod": [], "dev": [] }));
    }

    Ok(())
}

#[laravel::test]
async fn the_log_tells_who_did_what(app: Application) -> laravel::Result<()> {
    let (shop, boss) = open(&app).await?;
    let nobody = User::factory().create().await?;
    app.post(shop.url("/service-accounts"))
        .acting_as(&nobody)
        .json(json!({ "name": "ci" }))
        .await
        .assert_forbidden()
        .assert_json_path("message", "Missing scope token:write");
    app.post(shop.url("/service-accounts"))
        .acting_as(&shop.owner)
        .json(json!({ "name": "ci" }))
        .await
        .assert_created();
    AuditEntry::note(&boss, "sign_in", "", "", "").await?;

    let log = app.get(shop.url("/audit")).acting_as(&shop.owner).await;
    log.assert_ok().assert_fits("audit_list").assert_json(json!({ "data": [
        { "operation": "service_accounts.store", "outcome": "allowed", "principal": shop.owner.address(), "scope": "token:write" },
        { "operation": "service_accounts.store", "outcome": "denied", "principal": nobody.address(), "scope": "token:write" },
    ] }));
    log.assert_json_count_at("data", 2);
    app.get("/api/v1/instance/audit")
        .acting_as(&boss)
        .await
        .assert_ok()
        .assert_fits("instance_audit_list")
        .assert_json(json!({ "data": [{ "operation": "sign_in", "project": "" }] }));
    app.get("/api/v1/instance/audit")
        .acting_as(&shop.owner)
        .await
        .assert_forbidden();

    for (search, found) in [("SERVICE_", 2), (nobody.address(), 1), ("nothing", 0), ("", 2)] {
        app.get(shop.url(&format!("/audit?search={search}")))
            .acting_as(&shop.owner)
            .await
            .assert_json_count_at("data", found);
    }

    Ok(())
}

#[laravel::test]
async fn the_log_comes_in_pages(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;

    for number in 0..5 {
        AuditEntry::note(&shop.owner, &format!("step_{number}"), &shop.project.slug, "", "").await?;
    }

    let first = app
        .get(shop.url("/audit?limit=2&search=step"))
        .acting_as(&shop.owner)
        .await;
    first
        .assert_fits("audit_list")
        .assert_json(json!({ "data": [{ "operation": "step_4" }, { "operation": "step_3" }], "per_page": 2 }));
    let next = first.json()["next_page_url"].as_str().unwrap().to_owned();
    assert!(next.contains("search=step"));
    app.get(&next)
        .acting_as(&shop.owner)
        .await
        .assert_fits("audit_list")
        .assert_json(json!({ "data": [{ "operation": "step_2" }, { "operation": "step_1" }] }));

    Ok(())
}

#[laravel::test]
async fn the_log_is_exported_as_lines(app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;

    for number in 0..3 {
        AuditEntry::note(&shop.owner, &format!("step_{number}"), &shop.project.slug, "", "").await?;
    }

    let export = app.get(shop.url("/audit/export")).acting_as(&shop.owner).await;
    export
        .assert_ok()
        .assert_header("content-type", "application/x-ndjson")
        .assert_download(&format!("{}-audit.jsonl", shop.project.slug));
    let lines: Vec<serde_json::Value> = export
        .text()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    let operations: Vec<_> = lines.iter().map(|line| line["operation"].as_str().unwrap()).collect();
    assert_eq!(operations[..3], ["step_0", "step_1", "step_2"]);
    // Whoever takes the log away is in the log.
    let last = AuditEntry::query()
        .order_by(AuditEntry::id.desc())
        .first_or_fail()
        .await?;
    assert_eq!(
        (last.operation.as_str(), last.outcome),
        ("audit.export", Outcome::Allowed)
    );

    Ok(())
}
