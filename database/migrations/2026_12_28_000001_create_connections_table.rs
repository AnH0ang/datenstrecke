use laravel::db::{self, Transaction};

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("merge_requests", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("branch").length(128);
            table.string("title").length(200);
            table.text("description").default("");
            table.string("status").length(8).default("open");
            table.foreign_uuid("author_id").references("users").restrict_on_delete();
            table.foreign_uuid("merged_by_id").nullable().references("users").restrict_on_delete();
            table.string("merged_commit").length(40).default("");
            table.timestamps_tz();
        })
        .await?;

    db::query!(
        tx,
        "CREATE UNIQUE INDEX merge_requests_one_open ON merge_requests (project_id, branch) WHERE status = 'open'"
    )
    .statement()
    .await?;

    tx.schema()
        .create("connections", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("name").length(64);
            table.string("description").length(200).default("");
            table.timestamps_tz();
            table.unique(["project_id", "name"]);
        })
        .await?;

    tx.schema()
        .create("connection_bindings", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("connection_id").constrained().cascade_on_delete();
            table.string("kind").length(8);
            table.string("driver").length(32);
            table.jsonb("config");
            table.text("secrets");
            table.timestamp_tz("tested_at").nullable();
            table.string("test_error").length(500).default("");
            table.timestamps_tz();
            table.unique(["connection_id", "kind"]);
        })
        .await?;

    tx.schema()
        .create("channels", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("name").length(64);
            table.string("kind").length(16);
            table.string("target").length(500).default("");
            table.text("url").nullable();
            table.timestamp_tz("sent_at").nullable();
            table.string("send_error").length(500).default("");
            table.timestamps_tz();
            table.unique(["project_id", "name"]);
        })
        .await
}
