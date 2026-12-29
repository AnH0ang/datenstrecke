use std::collections::HashMap;

use laravel::db;
use laravel::time::Timestamp;

use crate::models::Project;

/// What an environment holds.
#[derive(Clone, Debug, Default, PartialEq, Eq, db::FromRow)]
pub struct Usage {
    environment: String,
    /// Bytes of the snapshots that were built there first.
    pub storage: i64,
    pub last_built_at: Option<Timestamp>,
}

impl Project {
    /// What some environments hold, by their names.
    pub async fn usage(&self, environments: &[String]) -> laravel::Result<HashMap<String, Usage>> {
        if environments.is_empty() {
            return Ok(HashMap::new());
        }

        // The newest run that built something is found from the end, whatever the number of runs before it.
        let found = db::query!(
            "SELECT wanted.environment, coalesce(sizes.storage, 0)::bigint AS storage, last.finished_at AS last_built_at
             FROM unnest(array[{...environments}]::text[]) AS wanted (environment)
             LEFT JOIN (
                SELECT environment, sum(size) AS storage FROM snapshots
                WHERE project_id = {self.id} GROUP BY environment
             ) AS sizes ON sizes.environment = wanted.environment
             LEFT JOIN LATERAL (
                SELECT built.finished_at FROM runs
                JOIN LATERAL (
                    SELECT max(finished_at) AS finished_at FROM run_steps
                    WHERE run_id = runs.id AND status NOT IN ('kept', 'inlined', 'skipped', 'reused')
                ) AS built ON built.finished_at IS NOT NULL
                WHERE runs.project_id = {self.id} AND runs.environment = wanted.environment
                ORDER BY runs.id DESC LIMIT 1
             ) AS last ON true"
        )
        .select_as::<Usage>()
        .await?;

        Ok(found
            .into_iter()
            .map(|usage| (usage.environment.clone(), usage))
            .collect())
    }
}
