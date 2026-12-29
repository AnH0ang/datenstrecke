use laravel::db::{self, Transaction};

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("roles", |table| {
            table.uuid("id").primary();
            table.string("name").length(64).unique();
            table.string("description").length(200).default("");
            table.jsonb("scopes");
            table.boolean("preset").default(false);
            table.timestamps_tz();
        })
        .await?;

    tx.schema()
        .create("role_bindings", |table| {
            table.uuid("id").primary();
            table.foreign_uuid("role_id").constrained().restrict_on_delete();
            table.foreign_uuid("user_id").nullable().index().constrained().cascade_on_delete();
            table.foreign_uuid("group_id").nullable().index().constrained().cascade_on_delete();
            table.foreign_uuid("project_id").nullable().index().constrained().cascade_on_delete();
            table.string("environments").length(8).default("all");
            table.timestamps_tz();
        })
        .await?;

    db::query!(
        tx,
        "ALTER TABLE role_bindings
         ADD CONSTRAINT role_bindings_one_principal CHECK ((user_id IS NULL) <> (group_id IS NULL)),
         ADD CONSTRAINT role_bindings_unique
             UNIQUE NULLS NOT DISTINCT (role_id, user_id, group_id, project_id, environments)"
    )
    .statement()
    .await?;

    tx.schema()
        .create("audit_entries", |table| {
            table.id();
            table.string("principal").length(254);
            table.string("token").length(64);
            table.string("operation").length(64);
            table.string("scope").length(64);
            table.string("project").length(64);
            table.string("environment").length(128);
            table.string("target").length(300);
            table.string("outcome").length(16);
            table.string("request_id").length(64);
            table.timestamp_tz("created_at");
            table.index(["project", "id"]);
        })
        .await
}
