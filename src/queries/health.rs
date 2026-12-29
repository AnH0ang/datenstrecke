use std::collections::HashMap;

use laravel::db;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::RunStatus;

/// How an environment of a project is doing.
#[derive(Clone, Debug, Default, Serialize)]
pub struct Health {
    pub last_run: Option<LastRun>,
    /// Checks that keep the newest build of a dataset from being the current one. Warnings are not counted.
    pub failing_checks: i64,
    /// Approvals that somebody has to give.
    pub waiting: i64,
}

#[derive(Clone, Debug, Serialize)]
pub struct LastRun {
    pub id: Uuid,
    pub status: RunStatus,
    pub created_at: Timestamp,
    pub finished_at: Option<Timestamp>,
    pub trigger: String,
}

#[derive(db::FromRow)]
struct Found {
    project_id: Uuid,
    failing_checks: i64,
    waiting: i64,
    id: Option<Uuid>,
    status: Option<RunStatus>,
    created_at: Option<Timestamp>,
    finished_at: Option<Timestamp>,
    trigger: Option<String>,
}

impl Health {
    /// The same environment of many projects, with one query.
    pub async fn of(projects: &[Uuid], environment: &str) -> laravel::Result<HashMap<Uuid, Self>> {
        if projects.is_empty() {
            return Ok(HashMap::new());
        }

        // The newest results are found by jumping from one dataset to the next in the index, because a project keeps the
        // results of every build that it ever had.
        let found = db::query!(
            "SELECT projects.id AS project_id,
                last.id, last.status, last.created_at, last.finished_at, last.trigger,
                (
                    SELECT count(*) FROM approvals JOIN runs ON runs.id = approvals.run_id
                    WHERE approvals.status = 'waiting'
                        AND runs.project_id = projects.id AND runs.environment = {environment}
                ) AS waiting,
                (
                    WITH RECURSIVE newest AS (
                        (
                            SELECT node, run_id FROM check_results
                            WHERE project_id = projects.id AND environment = {environment}
                            ORDER BY node, id DESC LIMIT 1
                        )
                        UNION ALL
                        SELECT following.node, following.run_id FROM newest, LATERAL (
                            SELECT node, run_id FROM check_results
                            WHERE project_id = projects.id AND environment = {environment} AND node > newest.node
                            ORDER BY node, id DESC LIMIT 1
                        ) AS following
                    )
                    SELECT count(*) FROM newest
                    JOIN check_results AS results ON results.run_id = newest.run_id AND results.node = newest.node
                    WHERE results.status = 'failed' AND results.severity = 'error'
                ) AS failing_checks
             FROM projects
             LEFT JOIN LATERAL (
                SELECT id, status, created_at, finished_at, trigger FROM runs
                WHERE project_id = projects.id AND environment = {environment}
                ORDER BY id DESC LIMIT 1
             ) AS last ON true
             WHERE projects.id IN ({...projects})"
        )
        .select_as::<Found>()
        .await?;

        Ok(found
            .into_iter()
            .map(|found| (found.project_id, found.into()))
            .collect())
    }
}

impl From<Found> for Health {
    fn from(found: Found) -> Self {
        let last_run = found
            .id
            .zip(found.status)
            .zip(found.created_at)
            .map(|((id, status), created_at)| LastRun {
                id,
                status,
                created_at,
                finished_at: found.finished_at,
                trigger: found.trigger.unwrap_or_default(),
            });

        Self {
            last_run,
            failing_checks: found.failing_checks,
            waiting: found.waiting,
        }
    }
}
