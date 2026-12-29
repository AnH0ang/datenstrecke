use std::collections::HashMap;

use datenstrecke_engine::store::Manifest;
use laravel::db;

use crate::models::{Pointer, Project, Snapshot};

impl Project {
    /// Dataset to the fingerprint of its current snapshot.
    pub async fn current(&self, environment: &str) -> laravel::Result<HashMap<String, String>> {
        let pointers = db::query!(
            "SELECT node, fingerprint FROM pointers WHERE project_id = {self.id} AND environment = {environment}"
        )
        .select_as::<(String, String)>()
        .await?;

        Ok(pointers.into_iter().collect())
    }

    pub async fn current_snapshot(&self, environment: &str, node: &str) -> laravel::Result<Option<Snapshot>> {
        let pointer = Pointer::query()
            .filter(Pointer::project_id.eq(self.id) & Pointer::environment.eq(environment) & Pointer::node.eq(node))
            .with(Pointer::snapshot)
            .first()
            .await?;

        Ok(pointer.map(|pointer| Snapshot::clone(&pointer.snapshot)))
    }

    /// The snapshots that an environment has built or pointed at, the newest first.
    pub fn snapshots_of(&self, environment: &str, node: &str) -> laravel::db::Builder<Snapshot> {
        let used = db::raw!(
            "fingerprint IN (
                SELECT fingerprint FROM run_steps
                WHERE project_id = {self.id} AND environment = {environment} AND outputs @> to_jsonb({node}::text)
                UNION
                SELECT fingerprint FROM pointers
                WHERE project_id = {self.id} AND environment = {environment} AND node = {node}
            )"
        );

        Snapshot::query()
            .filter(Snapshot::project_id.eq(self.id) & Snapshot::node.eq(node))
            .filter(used)
            .order_by(Snapshot::built_at.desc())
    }
}

impl Snapshot {
    /// Everything that the engine recorded about it.
    pub async fn whole(&self) -> laravel::Result<Manifest> {
        let stored = self.manifest().first_or_fail().await?;

        Ok(serde_json::from_value(stored.manifest)?)
    }
}
