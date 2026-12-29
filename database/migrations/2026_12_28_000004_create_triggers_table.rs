use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("triggers", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("name").length(64);
            table.string("cron").length(128);
            table.string("timezone").length(64);
            table.boolean("paused").default(false);
            table.timestamp_tz("next_run_at").nullable().index();
            table.timestamps_tz();
            table.unique(["project_id", "name"]);
        })
        .await?;

    tx.schema()
        .create("pools", |table| {
            table.uuid("id").primary();
            table.string("name").length(64).unique();
            table.string("description").length(200).default("");
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .create("workers", |table| {
            table.string("id").primary();
            table.jsonb("pools");
            table.timestamp_tz("seen_at");
        })
        .await?;

    tx.schema()
        .create("notebook_sessions", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("environment").length(128);
            table.string("path").length(300);
            table.foreign_uuid("owner_id").references("users").cascade_on_delete();
            table.string("status").length(16);
            table.string("address").length(128).default("");
            table.string("error").length(500).default("");
            table.string("commit").length(40).default("");
            table.timestamp_tz("seen_at").nullable();
            table.timestamp_tz("stopped_at").nullable();
            table.timestamp_tz("ended_at").nullable();
            table.timestamps_tz();
            table.index(["project_id", "environment", "status"]);
        })
        .await
}
