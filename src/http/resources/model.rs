use datenstrecke_engine::learning::ModelInput;
use indexmap::IndexMap;
use laravel::time::Timestamp;
use serde::Serialize;
use serde_json::{Map, Value};

use super::{CheckResource, SnapshotResource};
use crate::models::{ModelCard, Snapshot};
use crate::queries::{Version, Warning};

/// What people wrote about a model.
#[derive(Clone, Debug, Default, Serialize)]
pub struct CardResource {
    pub purpose: String,
    pub limitations: String,
    pub contact: String,
    pub editor: String,
    pub updated_at: Option<Timestamp>,
}

/// `edited_by` has to be loaded.
impl From<ModelCard> for CardResource {
    fn from(card: ModelCard) -> Self {
        Self {
            editor: card
                .edited_by
                .as_ref()
                .map(|user| user.label().to_owned())
                .unwrap_or_default(),
            purpose: card.purpose,
            limitations: card.limitations,
            contact: card.contact,
            updated_at: Some(card.updated_at),
        }
    }
}

/// One version of a model, with its evaluations and the environments that use it.
#[derive(Clone, Debug, Serialize)]
pub struct VersionResource {
    pub version: String,
    pub run_id: String,
    pub task: String,
    pub target: String,
    pub features: Vec<String>,
    pub inputs: Vec<ModelInput>,
    pub classes: Vec<String>,
    pub params: Map<String, Value>,
    pub trained_on: String,
    pub metrics: IndexMap<String, f64>,
    pub importance: Vec<Value>,
    pub estimators: Vec<String>,
    pub minimized: Vec<String>,
    pub learning: Vec<Value>,
    pub trees: u64,
    pub warnings: Vec<Warning>,
    pub note: String,
    pub tags: Vec<String>,
    pub lock: String,
    pub snapshot: SnapshotResource,
    pub environments: Vec<String>,
    pub checks: Vec<CheckResource>,
    pub evaluations: Vec<EvaluationResource>,
}

impl From<Version> for VersionResource {
    fn from(version: Version) -> Self {
        let note = version.snapshot.note.as_ref();

        Self {
            inputs: version.inputs(),
            classes: version.classes(),
            estimators: version.estimators(),
            minimized: version.minimized(),
            note: note.map(|note| note.text.clone()).unwrap_or_default(),
            tags: note.map(|note| note.tags.to_vec()).unwrap_or_default(),
            snapshot: (&version.snapshot).into(),
            version: version.recorded.model.version,
            run_id: version.recorded.model.run_id,
            task: version.recorded.model.task,
            target: version.recorded.model.spec.target,
            features: version.recorded.model.spec.features,
            params: version.recorded.model.params,
            trained_on: version.recorded.model.trained_on,
            lock: version.recorded.model.lock,
            importance: version.recorded.importance,
            learning: version.recorded.learning,
            trees: version.recorded.trees,
            warnings: version.recorded.warnings,
            metrics: version.snapshot.metrics.0,
            environments: version.environments,
            checks: version.checks.into_iter().map(Into::into).collect(),
            evaluations: version.evaluations.iter().map(Into::into).collect(),
        }
    }
}

/// One measurement of a version. Its report is read on its own.
#[derive(Clone, Debug, Serialize)]
pub struct EvaluationResource {
    pub node: String,
    pub fingerprint: String,
    pub built_at: Timestamp,
    pub metrics: IndexMap<String, f64>,
    pub minimized: Vec<String>,
}

impl From<&Snapshot> for EvaluationResource {
    fn from(evaluation: &Snapshot) -> Self {
        Self {
            node: evaluation.node.clone(),
            fingerprint: evaluation.fingerprint.clone(),
            built_at: evaluation.built_at,
            metrics: evaluation.metrics.0.clone(),
            minimized: evaluation.less_is_better(),
        }
    }
}
