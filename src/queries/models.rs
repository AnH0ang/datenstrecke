use std::collections::HashMap;

use datenstrecke_engine::learning::metrics::is_minimized;
use datenstrecke_engine::learning::{ModelInput, ModelManifest};
use laravel::db;
use laravel::str::Uuid;
use laravel::task;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::access::PROD;
use crate::models::{CheckResult, CheckStatus, ModelCard, Pointer, Project, Severity, Snapshot, SnapshotKind};

/// One version of a model with everything that is known about it. The note of the snapshot is loaded.
pub struct Version {
    pub snapshot: Snapshot,
    pub recorded: Recorded,
    /// Where it is the current one, `prod` first.
    pub environments: Vec<String>,
    pub checks: Vec<CheckResult>,
    /// The snapshots of the evaluations that measured it, the newest first. Their reports are large and stay behind.
    pub evaluations: Vec<Snapshot>,
}

/// What only the manifest of a version knows. The rest of it is many times larger.
#[derive(db::FromRow)]
pub struct Recorded {
    snapshot_id: Uuid,
    #[db(json)]
    pub model: ModelManifest,
    /// Pairs of a feature and its weight.
    #[db(json)]
    pub importance: Vec<Value>,
    #[db(json)]
    pub learning: Vec<Value>,
    #[db(json)]
    pub trees: u64,
    #[db(json)]
    pub warnings: Vec<Warning>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Warning {
    pub code: String,
    pub message: String,
}

impl Project {
    /// The versions of a model, the newest first, or only the one with a fingerprint.
    pub async fn model_versions(&self, node: &str, fingerprint: Option<&str>) -> laravel::Result<Vec<Version>> {
        let snapshots = Snapshot::query()
            .filter(Snapshot::project_id.eq(self.id) & Snapshot::node.eq(node))
            .filter(Snapshot::kind.eq(SnapshotKind::Model))
            .filter(Snapshot::fingerprint.eq_if_some(fingerprint))
            .with(Snapshot::note)
            .order_by(Snapshot::built_at.desc())
            .get()
            .await?;
        let fingerprints: Vec<_> = snapshots.iter().map(|snapshot| snapshot.fingerprint.clone()).collect();

        if fingerprints.is_empty() {
            return Ok(Vec::new());
        }

        let ids: Vec<_> = snapshots.iter().map(|snapshot| snapshot.id).collect();
        let (mut recorded, mut environments, mut checks, mut evaluations) = task::try_join!(
            recorded(ids),
            self.uses(node),
            self.checks_of(node, &fingerprints),
            self.evaluations_of(node, &fingerprints)
        )?;

        Ok(snapshots
            .into_iter()
            .filter_map(|snapshot| {
                Some(Version {
                    // A snapshot is written together with its manifest.
                    recorded: recorded.remove(&snapshot.id)?,
                    environments: environments.remove(&snapshot.fingerprint).unwrap_or_default(),
                    checks: checks.remove(&snapshot.fingerprint).unwrap_or_default(),
                    evaluations: evaluations.remove(&snapshot.fingerprint).unwrap_or_default(),
                    snapshot,
                })
            })
            .collect())
    }

    /// One version of a model, or nothing for a fingerprint of something else.
    pub async fn model_version(&self, node: &str, fingerprint: &str) -> laravel::Result<Option<Snapshot>> {
        self.snapshot_of(SnapshotKind::Model, node, fingerprint).await
    }

    pub async fn evaluation(&self, node: &str, fingerprint: &str) -> laravel::Result<Option<Snapshot>> {
        self.snapshot_of(SnapshotKind::Evaluation, node, fingerprint).await
    }

    async fn snapshot_of(
        &self,
        kind: SnapshotKind,
        node: &str,
        fingerprint: &str,
    ) -> laravel::Result<Option<Snapshot>> {
        Snapshot::query()
            .filter(Snapshot::project_id.eq(self.id) & Snapshot::node.eq(node))
            .filter(Snapshot::fingerprint.eq(fingerprint) & Snapshot::kind.eq(kind))
            .first()
            .await
    }

    /// What people wrote about a model.
    pub async fn model_card(&self, node: &str) -> laravel::Result<Option<ModelCard>> {
        ModelCard::query()
            .filter(ModelCard::project_id.eq(self.id) & ModelCard::node.eq(node))
            .with(ModelCard::edited_by)
            .first()
            .await
    }

    /// Fingerprint to the environments that use it.
    async fn uses(&self, node: &str) -> laravel::Result<HashMap<String, Vec<String>>> {
        let mut pointers = Pointer::query()
            .filter(Pointer::project_id.eq(self.id) & Pointer::node.eq(node))
            .get()
            .await?;
        pointers.sort_by_key(|pointer| (pointer.environment != PROD, pointer.environment.clone()));
        let mut found = HashMap::<_, Vec<_>>::new();

        for pointer in pointers {
            found.entry(pointer.fingerprint).or_default().push(pointer.environment);
        }

        Ok(found)
    }

    /// Fingerprint to the newest result of each check, whichever environment it ran in.
    async fn checks_of(
        &self,
        node: &str,
        fingerprints: &[String],
    ) -> laravel::Result<HashMap<String, Vec<CheckResult>>> {
        let newest = db::raw!(
            "id IN (
                SELECT DISTINCT ON (fingerprint, key) id FROM check_results
                WHERE project_id = {self.id} AND node = {node} AND fingerprint IN ({...fingerprints})
                ORDER BY fingerprint, key, created_at DESC
            )"
        );
        let results = CheckResult::query()
            .filter(newest)
            .order_by(CheckResult::place)
            .get()
            .await?;
        let mut found = HashMap::<_, Vec<_>>::new();

        for result in results {
            found.entry(result.fingerprint.clone()).or_default().push(result);
        }

        Ok(found)
    }

    /// Fingerprint of a version to the evaluations that measured it.
    async fn evaluations_of(
        &self,
        node: &str,
        fingerprints: &[String],
    ) -> laravel::Result<HashMap<String, Vec<Snapshot>>> {
        let evaluations = Snapshot::query()
            .filter(Snapshot::project_id.eq(self.id) & Snapshot::kind.eq(SnapshotKind::Evaluation))
            .filter(db::raw!("inputs ->> {node}::text IN ({...fingerprints})"))
            .order_by(Snapshot::built_at.desc())
            .get()
            .await?;
        let mut found = HashMap::<_, Vec<_>>::new();

        for evaluation in evaluations {
            if let Some(measured) = evaluation.inputs.get(node).cloned() {
                found.entry(measured).or_default().push(evaluation);
            }
        }

        Ok(found)
    }
}

/// The parts of the manifests that lists need, taken out by the database.
async fn recorded(snapshots: Vec<Uuid>) -> laravel::Result<HashMap<Uuid, Recorded>> {
    let found = db::query!(
        "SELECT snapshot_id, whole.model,
            coalesce(report.importance, '[]') AS importance, coalesce(report.learning, '[]') AS learning,
            coalesce(report.trees, '0') AS trees, coalesce(report.warnings, '[]') AS warnings
         FROM snapshot_manifests
         CROSS JOIN LATERAL json_to_record(manifest) AS whole (model json, report json)
         LEFT JOIN LATERAL json_to_record(whole.report)
            AS report (importance json, learning json, trees json, warnings json) ON true
         WHERE snapshot_id IN ({...snapshots})"
    )
    .select_as::<Recorded>()
    .await?;

    Ok(found
        .into_iter()
        .map(|recorded| (recorded.snapshot_id, recorded))
        .collect())
}

impl Version {
    /// What the model is made of. Empty for a version from before this was recorded.
    pub fn estimators(&self) -> Vec<String> {
        let members = self.recorded.model.recipe["members"].as_array().into_iter().flatten();

        members
            .filter_map(|member| member["estimator"].as_str())
            .map(str::to_owned)
            .collect()
    }

    /// The names of its classes. A regression has none.
    pub fn classes(&self) -> Vec<String> {
        self.recorded.model.spec.classes.iter().map(spelled).collect()
    }

    /// The metrics of which less is better.
    pub fn minimized(&self) -> Vec<String> {
        let model = &self.recorded.model;
        let less = |name: &&String| is_minimized(name) || (model.minimize && **name == model.metric);

        self.snapshot.metrics.keys().filter(less).cloned().collect()
    }

    /// The features as a form needs them. An older version knows only their types.
    pub fn inputs(&self) -> Vec<ModelInput> {
        let model = &self.recorded.model;

        if !model.inputs.is_empty() {
            return model.inputs.clone();
        }

        let typed = model.schema.iter().map(|(name, kind)| ModelInput {
            name: name.clone(),
            kind: kind.clone(),
            typical: Value::Null,
            min: None,
            max: None,
            choices: Vec::new(),
        });

        typed.collect()
    }
}

impl Snapshot {
    /// Of an evaluation: the metrics of which less is better. An older one has the usual metrics only.
    pub fn less_is_better(&self) -> Vec<String> {
        match &self.minimized {
            Some(minimized) => minimized.to_vec(),
            None => self.metrics.keys().filter(|name| is_minimized(name)).cloned().collect(),
        }
    }

    /// The check that keeps it from being the current one in an environment: one whose newest result is an error.
    pub async fn held_back_in(&self, environment: &str) -> laravel::Result<Option<CheckResult>> {
        let newest = db::raw!(
            "id IN (
                SELECT DISTINCT ON (key) id FROM check_results
                WHERE project_id = {self.project_id} AND node = {self.node} AND fingerprint = {self.fingerprint}
                    AND environment = {environment}
                ORDER BY key, created_at DESC
            )"
        );

        CheckResult::query()
            .filter(newest)
            .filter(CheckResult::status.eq(CheckStatus::Failed) & CheckResult::severity.eq(Severity::Error))
            .order_by(CheckResult::place)
            .first()
            .await
    }
}

/// A value as Python writes it, because that is how a question about a class names it.
pub fn spelled(value: &Value) -> String {
    match value {
        Value::Null => "None".to_owned(),
        Value::Bool(true) => "True".to_owned(),
        Value::Bool(false) => "False".to_owned(),
        Value::String(text) => text.clone(),
        other => other.to_string(),
    }
}
