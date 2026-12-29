use std::collections::HashMap;

use laravel::db;
use laravel::prelude::*;
use laravel::str::Uuid;

use crate::models::{Project, Run, RunStep};

impl Run {
    /// How the steps are called that make a dataset or are called like it.
    pub fn touches(node: &str) -> db::Condition {
        Self::steps.exists_where(RunStep::node.eq(node) | db::raw!("outputs @> to_jsonb({node}::text)"))
    }
}

impl Project {
    /// The seconds that the last build of each step took.
    pub async fn usual_durations(&self, nodes: &[String]) -> laravel::Result<HashMap<String, f64>> {
        if nodes.is_empty() {
            return Ok(HashMap::new());
        }

        let found = db::query!(
            "SELECT DISTINCT ON (node) node, extract(epoch FROM finished_at - started_at)::float8
             FROM run_steps
             WHERE project_id = {self.id} AND node IN ({...nodes}) AND status = 'built'
                AND started_at IS NOT NULL AND finished_at IS NOT NULL
             ORDER BY node, created_at DESC"
        )
        .select_as::<(String, f64)>()
        .await?;

        Ok(found.into_iter().collect())
    }

    /// The newest execution of every step that did something, or tried to.
    pub async fn latest_steps(&self, environment: &str) -> laravel::Result<HashMap<String, RunStep>> {
        let newest = db::raw!(
            "id IN (
                SELECT DISTINCT ON (node) id FROM run_steps
                WHERE project_id = {self.id} AND environment = {environment}
                    AND status NOT IN ('kept', 'inlined', 'skipped', 'reused')
                ORDER BY node, created_at DESC
            )"
        );
        let steps = RunStep::query().filter(newest).get().await?;

        Ok(steps.into_iter().map(|step| (step.node.clone(), step)).collect())
    }
}

impl RunStep {
    /// How many steps of each run fit a condition.
    pub async fn counts(runs: &[Uuid], condition: db::Condition) -> laravel::Result<HashMap<Uuid, u64>> {
        let counted = db::table("run_steps")
            .select((db::col("run_id"), db::col("*").count().alias("steps")))
            .filter(db::col("run_id").is_in(runs.to_vec()))
            .filter(condition)
            .group_by(["run_id"])
            .get::<(Uuid, i64)>()
            .await?;

        Ok(counted
            .into_iter()
            .map(|(run, steps)| (run, steps.unsigned_abs()))
            .collect())
    }
}
