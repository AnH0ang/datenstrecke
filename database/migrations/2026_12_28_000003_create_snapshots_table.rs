use laravel::db::{self, Transaction};

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("snapshots", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("node").length(128);
            table.string("fingerprint").length(32);
            table.string("kind").length(16);
            table.big_integer("rows").nullable();
            table.big_integer("size");
            table.double("duration");
            table.string("commit").length(40).default("");
            table.string("environment").length(128);
            table.foreign_uuid("run_id").nullable().index().constrained().null_on_delete();
            // The order of the metrics counts, which `jsonb` does not keep...
            table.json("columns");
            table.json("metrics");
            table.json("minimized").nullable();
            table.json("inputs");
            table.string("version").length(32).default("");
            table.timestamp_tz("built_at");
            table.timestamps_tz();
            table.unique(["project_id", "node", "fingerprint"]);
            table.index(["project_id", "kind", "built_at"]);
        })
        .await?;

    tx.schema()
        .create("snapshot_manifests", |table| {
            table.foreign_uuid("snapshot_id").primary().constrained().cascade_on_delete();
            table.json("manifest");
        })
        .await?;

    tx.schema()
        .create("pointers", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("environment").length(128);
            table.string("node").length(128);
            table.string("fingerprint").length(32);
            table.foreign_uuid("snapshot_id").index().constrained().restrict_on_delete();
            table.foreign_uuid("moved_by_id").nullable().references("users").null_on_delete();
            table.timestamps_tz();
            table.unique(["project_id", "environment", "node"]);
        })
        .await?;

    tx.schema()
        .create("check_results", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("environment").length(128);
            table.string("node").length(128);
            table.string("fingerprint").length(32);
            table.foreign_uuid("run_id").nullable().index().constrained().null_on_delete();
            table.string("key").length(32);
            table.integer("index");
            table.string("type").length(32);
            table.string("label").length(500);
            table.string("severity").length(8);
            table.string("status").length(8);
            table.string("detail").length(500).default("");
            table.double("value").nullable();
            table.timestamp_tz("created_at");
            table.index(["project_id", "node", "fingerprint"]);
        })
        .await?;

    db::query!(
        tx,
        "CREATE INDEX check_results_latest ON check_results (project_id, environment, node, id DESC) INCLUDE (run_id)"
    )
    .statement()
    .await?;

    Ok(())
}
