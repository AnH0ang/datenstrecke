use std::collections::HashMap;

use laravel::db;
use laravel::prelude::*;

use crate::models::{CheckResult, CheckStatus, Project};

/// Dataset to the results of its newest run.
pub type LatestChecks = HashMap<String, Vec<CheckResult>>;

impl Project {
    /// The results of the newest run of every dataset, or of one.
    pub async fn latest_checks(&self, environment: &str, node: Option<&str>) -> laravel::Result<LatestChecks> {
        let newest = db::raw!(
            "(node, run_id) IN (
                SELECT DISTINCT ON (node) node, run_id FROM check_results
                WHERE project_id = {self.id} AND environment = {environment}
                ORDER BY node, created_at DESC
            )"
        );
        let results = CheckResult::query()
            .filter(CheckResult::project_id.eq(self.id) & CheckResult::environment.eq(environment))
            .filter(CheckResult::node.eq_if_some(node))
            .filter(newest)
            .order_by(CheckResult::place)
            .get()
            .await?;
        let mut found = LatestChecks::new();

        for result in results {
            found.entry(result.node.clone()).or_default().push(result);
        }

        Ok(found)
    }

    /// What the checks of the last days found, the oldest first.
    pub async fn check_history(
        &self,
        environment: &str,
        node: Option<&str>,
        days: i64,
    ) -> laravel::Result<Vec<CheckResult>> {
        let results = CheckResult::query()
            .filter(CheckResult::project_id.eq(self.id) & CheckResult::environment.eq(environment))
            .filter(CheckResult::node.eq_if_some(node))
            .filter(CheckResult::created_at.gt(laravel::now().minus(days.days())))
            .order_by(CheckResult::created_at)
            .order_by(CheckResult::place)
            .get()
            .await?;

        Ok(results.into_iter().collect())
    }
}

/// How a dataset stands: `none`, `failed`, `waiting`, `warned` or `passed`.
pub fn summary(checks: &[CheckResult]) -> &'static str {
    let has = |status| checks.iter().any(|check| check.status == status);

    match () {
        () if checks.is_empty() => "none",
        () if checks.iter().any(CheckResult::blocks) => "failed",
        () if has(CheckStatus::Waiting) => "waiting",
        () if has(CheckStatus::Failed) => "warned",
        () => "passed",
    }
}
