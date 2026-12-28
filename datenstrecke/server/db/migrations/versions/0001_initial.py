"""The first tables: made for a new installation, and taken over from Django for one from before version 0.4."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TIME = sa.DateTime(timezone=True)

LAST_OF_DJANGO = {
    ("access", "0004_blank_and_choices"),
    ("assistant", "0001_initial"),
    ("connections", "0003_blank_and_choices"),
    ("notebooks", "0003_blank_and_choices"),
    ("projects", "0003_blank_and_choices"),
    ("registry", "0001_initial"),
    ("runs", "0006_fingerprint_blank"),
    ("socialaccount", "0006_alter_socialaccount_extra_data"),
}
"""The state that the tables are taken over from."""

FOREIGN_KEYS = [
    # table, column, the table it points at, and what happens to the row when that one goes
    ("access_rolebinding", "group_id", "auth_group", "CASCADE"),
    ("access_rolebinding", "project_id", "projects_project", "CASCADE"),
    ("access_rolebinding", "role_id", "access_role", None),
    ("access_rolebinding", "user_id", "users_user", "CASCADE"),
    ("assistant_conversation", "project_id", "projects_project", "CASCADE"),
    ("assistant_conversation", "user_id", "users_user", "CASCADE"),
    ("assistant_languagemodel", "project_id", "projects_project", "CASCADE"),
    ("assistant_message", "conversation_id", "assistant_conversation", "CASCADE"),
    ("assistant_message", "parent_id", "assistant_message", "CASCADE"),
    ("authentication_token", "project_id", "projects_project", "CASCADE"),
    ("authentication_token", "user_id", "users_user", "CASCADE"),
    ("connections_binding", "connection_id", "connections_connection", "CASCADE"),
    ("connections_channel", "project_id", "projects_project", "CASCADE"),
    ("connections_connection", "project_id", "projects_project", "CASCADE"),
    ("notebooks_notebooksession", "owner_id", "users_user", "CASCADE"),
    ("notebooks_notebooksession", "project_id", "projects_project", "CASCADE"),
    ("projects_mergerequest", "author_id", "users_user", None),
    ("projects_mergerequest", "merged_by_id", "users_user", None),
    ("projects_mergerequest", "project_id", "projects_project", "CASCADE"),
    ("projects_project", "created_by_id", "users_user", "SET NULL"),
    ("registry_modelcard", "edited_by_id", "users_user", "SET NULL"),
    ("registry_modelcard", "project_id", "projects_project", "CASCADE"),
    ("registry_modelnote", "edited_by_id", "users_user", "SET NULL"),
    ("registry_modelnote", "snapshot_id", "runs_snapshot", "CASCADE"),
    ("runs_approval", "decided_by_id", "users_user", None),
    ("runs_approval", "run_id", "runs_run", "CASCADE"),
    ("runs_checkresult", "project_id", "projects_project", "CASCADE"),
    ("runs_checkresult", "run_id", "runs_run", "SET NULL"),
    ("runs_nodeexecution", "run_id", "runs_run", "CASCADE"),
    ("runs_pointer", "moved_by_id", "users_user", "SET NULL"),
    ("runs_pointer", "project_id", "projects_project", "CASCADE"),
    ("runs_pointer", "snapshot_id", "runs_snapshot", None),
    ("runs_run", "created_by_id", "users_user", None),
    ("runs_run", "project_id", "projects_project", "CASCADE"),
    ("runs_snapshot", "project_id", "projects_project", "CASCADE"),
    ("runs_snapshot", "run_id", "runs_run", "SET NULL"),
    ("runs_triggerstate", "project_id", "projects_project", "CASCADE"),
    ("users_identity", "user_id", "users_user", "CASCADE"),
    ("users_session", "user_id", "users_user", "CASCADE"),
    ("users_user", "project_id", "projects_project", "CASCADE"),
    ("users_user_groups", "group_id", "auth_group", "CASCADE"),
    ("users_user_groups", "user_id", "users_user", "CASCADE"),
]
INDEXES = [
    ("audit_newest", "access_auditentry", "created_at, id"),
    ("audit_newest_of_project", "access_auditentry", "project, created_at, id"),
    ("ix_users_user_project_id", "users_user", "project_id"),
    ("ix_access_rolebinding_group_id", "access_rolebinding", "group_id"),
    ("ix_access_rolebinding_project_id", "access_rolebinding", "project_id"),
    ("ix_access_rolebinding_user_id", "access_rolebinding", "user_id"),
    ("conversation_newest", "assistant_conversation", "project_id, user_id, updated_at"),
    ("ix_assistant_conversation_user_id", "assistant_conversation", "user_id"),
    ("ix_authentication_token_project_id", "authentication_token", "project_id"),
    ("ix_authentication_token_user_id", "authentication_token", "user_id"),
    ("ix_notebooks_notebooksession_owner_id", "notebooks_notebooksession", "owner_id"),
    ("ix_notebooks_notebooksession_project_id", "notebooks_notebooksession", "project_id"),
    ("ix_projects_mergerequest_project_id", "projects_mergerequest", "project_id"),
    ("ix_runs_run_created_by_id", "runs_run", "created_by_id"),
    ("run_newest", "runs_run", "project_id, environment, created_at DESC, id DESC"),
    ("ix_users_identity_user_id", "users_identity", "user_id"),
    ("ix_users_session_expires_at", "users_session", "expires_at"),
    ("ix_users_session_user_id", "users_session", "user_id"),
    ("ix_users_user_groups_group_id", "users_user_groups", "group_id"),
    ("ix_assistant_message_conversation_id", "assistant_message", "conversation_id"),
    ("ix_assistant_message_parent_id", "assistant_message", "parent_id"),
    ("check_history", "runs_checkresult", "project_id, environment, created_at"),
    ("check_newest", "runs_checkresult", "project_id, environment, node, created_at DESC"),
    ("ix_runs_checkresult_run_id", "runs_checkresult", "run_id"),
    ("execution_fingerprint", "runs_nodeexecution", "fingerprint"),
    ("ix_runs_snapshot_run_id", "runs_snapshot", "run_id"),
    ("ix_runs_pointer_snapshot_id", "runs_pointer", "snapshot_id"),
]
RENAMED = [
    ("access_rolebinding", "binding_one_principal", "ck_access_rolebinding_binding_one_principal"),
    ("projects_project", "projects_project_keep_days_check", "ck_projects_project_keep_days_positive"),
    ("projects_project", "projects_project_keep_snapshots_check", "ck_projects_project_keep_snapshots_positive"),
    ("runs_checkresult", "runs_checkresult_index_check", "ck_runs_checkresult_index_positive"),
    ("runs_nodeexecution", "runs_nodeexecution_attempts_check", "ck_runs_nodeexecution_attempts_positive"),
    ("access_role", "access_role_name_key", "uq_access_role_name"),
    ("auth_group", "auth_group_name_key", "uq_auth_group_name"),
    ("authentication_token", "authentication_token_digest_key", "uq_authentication_token_digest"),
    ("projects_project", "projects_project_slug_key", "uq_projects_project_slug"),
    ("registry_modelnote", "registry_modelnote_snapshot_id_key", "uq_registry_modelnote_snapshot_id"),
    ("runs_pool", "runs_pool_name_key", "uq_runs_pool_name"),
    ("users_identity", "socialaccount_socialaccount_provider_uid_fc810c6e_uniq", "identity_key"),
    ("users_user", "users_user_username_key", "uq_users_user_username"),
    ("users_user_groups", "users_user_groups_user_id_group_id_b88eab82_uniq", "user_group"),
]
"""Constraints that Django named by itself."""


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("django_migrations"):
        tables_adopt()
    else:
        tables_create()
    op.create_table(
        "users_session",
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Uuid, nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("expires_at", TIME, nullable=False),
        sa.PrimaryKeyConstraint("digest", name="pk_users_session"),
    )
    for table, column, target, rule in FOREIGN_KEYS:
        # Without a rule the row keeps the other one from going. That is checked at the end of a transaction, so that a
        # project can take both along.
        options = {"ondelete": rule} if rule else {"deferrable": True, "initially": "DEFERRED"}
        op.create_foreign_key(f"fk_{table}_{column}", table, target, [column], ["id"], **options)
    for name, table, columns in INDEXES:
        op.execute(f"CREATE INDEX {name} ON {table} ({columns})")
    op.execute("""
        CREATE INDEX execution_newest ON runs_nodeexecution (node, created_at DESC)
        WHERE status NOT IN ('kept', 'inlined', 'skipped', 'reused')
    """)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup to go back to a version from before 0.4")


def tables_adopt() -> None:
    """The tables of Django hold the same columns. Its keys, indexes and own tables go."""
    applied = {tuple(row) for row in op.get_bind().execute(sa.text("SELECT app, name FROM django_migrations"))}
    if missing := LAST_OF_DJANGO - applied:
        raise RuntimeError(f"Update to datenstrecke 0.3 first. The database lacks {sorted(missing)[0]}")
    op.execute("""
        DO $$
        DECLARE item record;
        BEGIN
            FOR item IN SELECT conrelid::regclass AS place, conname FROM pg_constraint
                        WHERE contype = 'f' AND connamespace = current_schema()::regnamespace
            LOOP EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', item.place, item.conname); END LOOP;
            FOR item IN SELECT indexname FROM pg_indexes
                        WHERE schemaname = current_schema() AND indexname <> 'merge_request_one_open'
                        AND NOT EXISTS (SELECT FROM pg_constraint WHERE conname = indexname)
            LOOP EXECUTE format('DROP INDEX %I', item.indexname); END LOOP;
        END $$
    """)
    op.execute("""
        DROP TABLE account_emailconfirmation, account_emailaddress, auth_group_permissions, auth_permission,
            django_admin_log, django_content_type, django_migrations, django_session, socialaccount_socialapp,
            socialaccount_socialtoken, users_user_user_permissions
    """)
    op.rename_table("socialaccount_socialaccount", "users_identity")
    op.execute("ALTER SEQUENCE socialaccount_socialaccount_id_seq RENAME TO users_identity_id_seq")
    op.execute("ALTER TABLE runs_nodeexecution DROP CONSTRAINT runs_nodeexecution_position_check")
    op.execute("""
        DO $$
        DECLARE item record;
        BEGIN
            FOR item IN SELECT conrelid::regclass AS place, conname FROM pg_constraint
                        WHERE contype = 'p' AND connamespace = current_schema()::regnamespace
                        AND conrelid <> 'alembic_version'::regclass
            LOOP EXECUTE format('ALTER TABLE %s RENAME CONSTRAINT %I TO %I',
                                item.place, item.conname, 'pk_' || item.place); END LOOP;
        END $$
    """)
    op.drop_column("users_user", "is_staff")
    op.drop_column("users_user", "is_superuser")
    op.add_column("runs_nodeexecution", sa.Column("pool", sa.String(64), nullable=False, server_default="default"))
    op.alter_column("runs_nodeexecution", "pool", server_default=None)
    op.add_column("runs_snapshot", sa.Column("summary", JSONB))
    op.execute("""
        UPDATE runs_snapshot SET summary = jsonb_build_object(
            'duration', coalesce(manifest -> 'duration', '0'),
            'columns', jsonb_path_query_array(manifest, '$.output.columns[*].name'),
            'metrics', coalesce(nullif(manifest -> 'metrics', 'null'), '{}'),
            'metric', coalesce(manifest #>> '{model,metric}', ''),
            'version', coalesce(manifest #>> '{model,version}', ''),
            'minimized', manifest #> '{report,minimized}',
            'inputs', coalesce(nullif(manifest #> '{parts,inputs}', 'null'), '{}')
        )
    """)
    op.alter_column("runs_snapshot", "summary", nullable=False)
    for table, name, new in RENAMED:
        op.execute(f'ALTER TABLE {table} RENAME CONSTRAINT "{name}" TO {new}')


def tables_create() -> None:
    """A new installation."""
    op.create_table(
        "access_auditentry",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("principal", sa.String(254), nullable=False),
        sa.Column("token", sa.String(64), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(64), nullable=False),
        sa.Column("project", sa.String(64), nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("target", sa.String(300), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
    )
    op.create_table(
        "access_role",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("scopes", JSONB, nullable=False),
        sa.Column("preset", sa.Boolean, nullable=False),
        sa.UniqueConstraint("name", name="uq_access_role_name"),
    )
    op.create_table(
        "auth_group",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.UniqueConstraint("name", name="uq_auth_group_name"),
    )
    op.create_table(
        "projects_project",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("remote_url", sa.String(500), nullable=False),
        sa.Column("remote_token", sa.Text),
        sa.Column("remote_synced_at", TIME),
        sa.Column("remote_error", sa.String(500), nullable=False),
        sa.Column("keep_snapshots", sa.Integer, nullable=False),
        sa.Column("keep_days", sa.Integer, nullable=False),
        sa.Column("created_by_id", sa.Uuid),
        sa.CheckConstraint("keep_days >= 0", name="keep_days_positive"),
        sa.CheckConstraint("keep_snapshots >= 0", name="keep_snapshots_positive"),
        sa.UniqueConstraint("slug", name="uq_projects_project_slug"),
    )
    op.create_table(
        "runs_pool",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.UniqueConstraint("name", name="uq_runs_pool_name"),
    )
    op.create_table(
        "assistant_languagemodel",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("secrets", JSONB, nullable=False),
        sa.Column("sees_rows", sa.Boolean, nullable=False),
        sa.Column("tested_at", TIME),
        sa.Column("test_error", sa.String(500), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="language_model_name"),
    )
    op.create_table(
        "connections_channel",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("target", sa.String(500), nullable=False),
        sa.Column("secrets", JSONB, nullable=False),
        sa.Column("sent_at", TIME),
        sa.Column("send_error", sa.String(500), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="channel_name"),
    )
    op.create_table(
        "connections_connection",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="connection_name"),
    )
    op.create_table(
        "runs_triggerstate",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("paused", sa.Boolean, nullable=False),
        sa.UniqueConstraint("project_id", "name", name="trigger_state_name"),
    )
    op.create_table(
        "users_user",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("username", sa.String(150), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("first_name", sa.String(150), nullable=False),
        sa.Column("last_name", sa.String(150), nullable=False),
        sa.Column("password", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("project_id", sa.Uuid),
        sa.Column("date_joined", TIME, nullable=False),
        sa.Column("last_login", TIME),
        sa.UniqueConstraint("username", name="uq_users_user_username"),
    )
    op.create_table(
        "access_rolebinding",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("role_id", sa.Uuid, nullable=False),
        sa.Column("user_id", sa.Uuid),
        sa.Column("group_id", sa.Integer),
        sa.Column("project_id", sa.Uuid),
        sa.Column("environments", sa.String(8), nullable=False),
        sa.UniqueConstraint(
            "role_id",
            "user_id",
            "group_id",
            "project_id",
            "environments",
            name="binding_unique",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint("(user_id IS NULL) <> (group_id IS NULL)", name="binding_one_principal"),
    )
    op.create_table(
        "assistant_conversation",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("user_id", sa.Uuid, nullable=False),
        sa.Column("revision", sa.String(64), nullable=False),
        sa.Column("record", sa.Text, nullable=False),
    )
    op.create_table(
        "authentication_token",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("user_id", sa.Uuid, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("prefix", sa.String(12), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("scopes", JSONB, nullable=False),
        sa.Column("expires_at", TIME, nullable=False),
        sa.Column("last_used_at", TIME),
        sa.UniqueConstraint("digest", name="uq_authentication_token_digest"),
    )
    op.create_table(
        "connections_binding",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("connection_id", sa.Uuid, nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("secrets", JSONB, nullable=False),
        sa.Column("tested_at", TIME),
        sa.Column("test_error", sa.String(500), nullable=False),
        sa.UniqueConstraint("connection_id", "kind", name="binding_kind"),
    )
    op.create_table(
        "notebooks_notebooksession",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("owner_id", sa.Uuid, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("address", sa.String(128), nullable=False),
        sa.Column("error", sa.String(500), nullable=False),
        sa.Column("commit", sa.String(40), nullable=False),
        sa.Column("seen_at", TIME),
        sa.Column("ended_at", TIME),
    )
    op.create_table(
        "projects_mergerequest",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("branch", sa.String(128), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("author_id", sa.Uuid, nullable=False),
        sa.Column("merged_by_id", sa.Uuid),
        sa.Column("merged_commit", sa.String(40), nullable=False),
    )
    op.create_table(
        "registry_modelcard",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("purpose", sa.Text, nullable=False),
        sa.Column("limitations", sa.Text, nullable=False),
        sa.Column("contact", sa.String(200), nullable=False),
        sa.Column("edited_by_id", sa.Uuid),
        sa.UniqueConstraint("project_id", "node", name="model_card_key"),
    )
    op.create_table(
        "runs_run",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("commit", sa.String(40), nullable=False),
        sa.Column("targets", JSONB, nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("run_date", sa.Date, nullable=False),
        sa.Column("force", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.String(1000), nullable=False),
        sa.Column("trigger", sa.String(64), nullable=False),
        sa.Column("plan", JSONB),
        sa.Column("created_by_id", sa.Uuid, nullable=False),
        sa.Column("started_at", TIME),
        sa.Column("finished_at", TIME),
    )
    op.create_table(
        "users_identity",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("provider", sa.String(200), nullable=False),
        sa.Column("uid", sa.String(191), nullable=False),
        sa.Column("extra_data", JSONB, nullable=False),
        sa.Column("user_id", sa.Uuid, nullable=False),
        sa.Column("date_joined", TIME, nullable=False),
        sa.Column("last_login", TIME, nullable=False),
        sa.UniqueConstraint("provider", "uid", name="identity_key"),
    )
    op.create_table(
        "users_user_groups",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.Uuid, nullable=False),
        sa.Column("group_id", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "group_id", name="user_group"),
    )
    op.create_table(
        "assistant_message",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("conversation_id", sa.Uuid, nullable=False),
        sa.Column("parent_id", sa.Uuid),
        sa.Column("content", sa.Text, nullable=False),
    )
    op.create_table(
        "runs_approval",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("run_id", sa.Uuid, nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("comment", sa.Text, nullable=False),
        sa.Column("decided_by_id", sa.Uuid),
        sa.Column("decided_at", TIME),
        sa.UniqueConstraint("run_id", "node", name="approval_node"),
    )
    op.create_table(
        "runs_checkresult",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(32), nullable=False),
        sa.Column("run_id", sa.Uuid),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("index", sa.Integer, nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("label", sa.String(500), nullable=False),
        sa.Column("severity", sa.String(8), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("detail", sa.String(500), nullable=False),
        sa.Column("value", sa.Double),
        sa.CheckConstraint("index >= 0", name="index_positive"),
    )
    op.create_table(
        "runs_nodeexecution",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("run_id", sa.Uuid, nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("outputs", JSONB, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("fingerprint", sa.String(32), nullable=False),
        sa.Column("needs", JSONB, nullable=False),
        sa.Column("pool", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("rows", sa.BigInteger),
        sa.Column("peak_memory", sa.BigInteger),
        sa.Column("error", sa.Text, nullable=False),
        sa.Column("started_at", TIME),
        sa.Column("finished_at", TIME),
        sa.CheckConstraint("attempts >= 0", name="attempts_positive"),
        sa.UniqueConstraint("run_id", "node", name="execution_node"),
    )
    op.create_table(
        "runs_snapshot",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("rows", sa.BigInteger),
        sa.Column("size", sa.BigInteger, nullable=False),
        sa.Column("commit", sa.String(40), nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("run_id", sa.Uuid),
        sa.Column("built_at", TIME, nullable=False),
        sa.Column("summary", JSONB, nullable=False),
        sa.Column("manifest", JSONB, nullable=False),
        sa.UniqueConstraint("project_id", "node", "fingerprint", name="snapshot_key"),
    )
    op.create_table(
        "registry_modelnote",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("snapshot_id", sa.Uuid, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("tags", JSONB, nullable=False),
        sa.Column("edited_by_id", sa.Uuid),
        sa.UniqueConstraint("snapshot_id", name="uq_registry_modelnote_snapshot_id"),
    )
    op.create_table(
        "runs_pointer",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
        sa.Column("project_id", sa.Uuid, nullable=False),
        sa.Column("environment", sa.String(128), nullable=False),
        sa.Column("node", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(32), nullable=False),
        sa.Column("snapshot_id", sa.Uuid, nullable=False),
        sa.Column("moved_by_id", sa.Uuid),
        sa.UniqueConstraint("project_id", "environment", "node", name="pointer_key"),
    )
    op.create_index(
        "merge_request_one_open",
        "projects_mergerequest",
        ["project_id", "branch"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
