use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("model_notes", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("snapshot_id").unique().constrained().cascade_on_delete();
            table.text("text").default("");
            table.jsonb("tags");
            table.foreign_uuid("edited_by_id").nullable().references("users").null_on_delete();
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .create("model_cards", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("node").length(128);
            table.text("purpose").default("");
            table.text("limitations").default("");
            table.string("contact").length(200).default("");
            table.foreign_uuid("edited_by_id").nullable().references("users").null_on_delete();
            table.timestamps_tz();
            table.unique(["project_id", "node"]);
        })
        .await?;

    tx.schema()
        .create("language_models", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.string("name").length(64);
            table.string("type").length(32);
            table.jsonb("config");
            table.text("secrets");
            table.boolean("sees_rows").default(false);
            table.timestamp_tz("tested_at").nullable();
            table.string("test_error").length(500).default("");
            table.timestamps_tz();
            table.unique(["project_id", "name"]);
        })
        .await?;

    tx.schema()
        .create("conversations", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("project_id").constrained().cascade_on_delete();
            table.foreign_uuid("user_id").constrained().cascade_on_delete();
            // Rows can hold the character 0, which `jsonb` refuses...
            table.json("messages");
            table.timestamps_tz();
            table.index(["project_id", "user_id", "updated_at"]);
        })
        .await
}
