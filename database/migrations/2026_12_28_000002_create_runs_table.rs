use laravel::db::{self, Transaction};

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("runs", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("environment").length(128);
            table.string("commit").length(40);
            table.jsonb("targets");
            table.jsonb("params");
            table.date("run_date");
            table.boolean("force").default(false);
            table.string("status").length(16);
            table.string("error").length(1000).default("");
            table.string("trigger").length(64).default("");
            table.foreign_uuid("created_by_id").references("users").restrict_on_delete();
            table.timestamp_tz("cancelled_at").nullable();
            table.timestamp_tz("started_at").nullable();
            table.timestamp_tz("finished_at").nullable();
            table.timestamps_tz();
            // The keys are in the order of their creation, so this also finds the newest run...
            table.index(["project_id", "environment", "id"]);
        })
        .await?;

    tx.schema()
        .create("run_plans", |table| {
            table.foreign_uuid("run_id").primary().constrained().cascade_on_delete();
            table.jsonb("plan");
        })
        .await?;

    tx.schema()
        .create("run_steps", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("run_id").constrained().cascade_on_delete();
            table.uuid("project_id");
            table.string("environment").length(128);
            table.string("node").length(128);
            table.string("type").length(32);
            table.jsonb("outputs");
            table.jsonb("stored");
            table.jsonb("needs");
            table.integer("position");
            table.string("action").length(16);
            table.string("reason").length(1000).default("");
            table.string("fingerprint").length(32).default("");
            table.string("pool").length(64);
            table.integer("retries");
            table.big_integer("timeout_seconds");
            table.string("status").length(16);
            table.integer("attempts").default(0);
            table.big_integer("rows").nullable();
            table.big_integer("peak_memory").nullable();
            table.text("error").default("");
            table.timestamp_tz("dispatched_at").nullable();
            table.timestamp_tz("started_at").nullable();
            table.timestamp_tz("finished_at").nullable();
            table.timestamps_tz();
            table.unique(["run_id", "node"]);
        })
        .await?;

    // The newest execution of a step that did something, whatever the number of runs before it...
    db::query!(
        tx,
        "CREATE INDEX run_steps_latest ON run_steps (project_id, environment, node, id DESC)
         WHERE status NOT IN ('kept', 'inlined', 'skipped', 'reused')"
    )
    .statement()
    .await?;
    db::query!(tx, "CREATE INDEX run_steps_built ON run_steps (project_id, node, id DESC) WHERE status = 'built'")
        .statement()
        .await?;

    // What a pool is busy with, whatever the number of steps that are done...
    db::query!(tx, "CREATE INDEX run_steps_running ON run_steps (pool) WHERE status = 'running'")
        .statement()
        .await?;

    tx.schema()
        .create("approvals", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("run_id").constrained().cascade_on_delete();
            table.string("node").length(128);
            table.string("fingerprint").length(32);
            table.string("status").length(16);
            table.text("comment").default("");
            table.foreign_uuid("decided_by_id").nullable().references("users").restrict_on_delete();
            table.timestamp_tz("decided_at").nullable();
            table.timestamps_tz();
            table.unique(["run_id", "node"]);
            table.index(["status"]);
        })
        .await
}
