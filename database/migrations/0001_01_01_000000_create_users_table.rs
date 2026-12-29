use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("projects", |table| {
            table.uuid("id").primary();
            table.string("slug").length(64).unique();
            table.string("description").length(500).default("");
            table.string("remote_url").length(500).default("");
            table.text("remote_token").nullable();
            table.timestamp_tz("remote_synced_at").nullable();
            table.string("remote_error").length(500).default("");
            table.big_integer("keep_snapshots").default(5);
            table.big_integer("keep_days").default(7);
            table.uuid("created_by_id").nullable();
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .create("users", |table| {
            table.uuid("id").primary();
            table.string("kind").length(16);
            table.string("name").length(150);
            table.string("email").length(254).nullable().unique();
            table.string("password").nullable();
            table.remember_token();
            table.foreign_uuid("project_id").nullable().index().constrained().cascade_on_delete();
            table.boolean("built_in").default(false);
            table.boolean("active").default(true);
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .alter("projects", |table| {
            table.foreign(["created_by_id"]).references("users", ["id"]).null_on_delete();
        })
        .await?;

    tx.schema()
        .create("groups", |table| {
            table.uuid("id").primary();
            table.string("name").length(150).unique();
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .create("group_user", |table| {
            table.foreign_uuid("group_id").constrained().cascade_on_delete();
            table.foreign_uuid("user_id").index().constrained().cascade_on_delete();
            table.primary(["group_id", "user_id"]);
        })
        .await?;

    tx.schema()
        .create("social_accounts", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("user_id").index().constrained().cascade_on_delete();
            table.string("provider").length(32);
            table.string("provider_id");
            table.timestamps_tz();
            table.unique(["provider", "provider_id"]);
        })
        .await?;

    tx.schema()
        .create("tokens", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("user_id").index().constrained().cascade_on_delete();
            table.foreign_uuid("project_id").index().constrained().cascade_on_delete();
            table.string("name").length(64);
            table.string("prefix").length(12);
            table.string("digest").length(64).unique();
            table.jsonb("scopes");
            table.timestamp_tz("expires_at");
            table.timestamp_tz("last_used_at").nullable();
            table.timestamps_tz();
        })
        .await
}
