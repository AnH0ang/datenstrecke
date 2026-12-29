use std::collections::HashMap;

use datenstrecke_engine::flow::Holds;
use datenstrecke_engine::project::Project as Definition;
use laravel::task;
use serde::Serialize;

use crate::models::{CheckResult, Pointer, Project, RunStep, Snapshot};

/// The two kinds of nodes in a flow.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Role {
    Dataset,
    Transform,
}

/// What an environment knows about a dataset or a transform, without looking at its sources.
#[derive(Clone, Debug)]
pub struct NodeState {
    pub node: String,
    pub role: Role,
    pub flow: String,
    /// The type of the transform, or of what writes the dataset. `input` for a dataset that is read.
    pub kind_of_step: String,
    /// Of a dataset: table, model or evaluation.
    pub kind: String,
    pub description: String,
    /// Of a dataset: the transform that writes it.
    pub transform: String,
    /// Of a transform: the datasets that it writes.
    pub outputs: Vec<String>,
    /// Of an external dataset: the connection that it lives in.
    pub connection: String,
    pub snapshot: Option<Snapshot>,
    pub checks: Vec<CheckResult>,
    pub last: Option<RunStep>,
}

impl Project {
    pub async fn node_states(&self, environment: &str, definition: &Definition) -> laravel::Result<Vec<NodeState>> {
        let pointers = async {
            let pointers = Pointer::query()
                .filter(Pointer::project_id.eq(self.id) & Pointer::environment.eq(environment))
                .with(Pointer::snapshot)
                .get()
                .await?;

            laravel::Result::Ok(
                pointers
                    .into_iter()
                    .map(|pointer| (pointer.node.clone(), Snapshot::clone(&pointer.snapshot)))
                    .collect(),
            )
        };
        let (mut snapshots, mut checks, last): (HashMap<String, Snapshot>, _, _) = task::try_join!(
            pointers,
            self.latest_checks(environment, None),
            self.latest_steps(environment)
        )?;
        let datasets = definition.datasets().iter().map(|(name, dataset)| {
            let (snapshot, step) = (snapshots.remove(name), definition.step_of(name));

            NodeState {
                node: name.clone(),
                role: Role::Dataset,
                flow: definition.file_of(name).to_owned(),
                kind_of_step: definition.type_of(step).to_owned(),
                kind: holds(
                    snapshot
                        .as_ref()
                        .map_or_else(|| definition.holds(name), |found| found.kind.holds()),
                ),
                description: dataset.description.clone(),
                transform: if step == name { String::new() } else { step.to_owned() },
                outputs: Vec::new(),
                connection: dataset.place.connection.clone().unwrap_or_default(),
                snapshot,
                checks: checks.remove(name).unwrap_or_default(),
                last: last.get(step).cloned(),
            }
        });
        let mut states: Vec<_> = datasets.collect();
        // Also one with an error, which is then no part of the graph.
        let declared = definition
            .entries
            .iter()
            .filter(|(_, entry)| entry.section.name() == "transforms");

        for (name, entry) in declared {
            let transform = definition.transforms().get(name);
            states.push(NodeState {
                node: name.clone(),
                role: Role::Transform,
                flow: entry.file.clone(),
                kind_of_step: transform
                    .map(|transform| transform.tag().to_owned())
                    .unwrap_or_default(),
                kind: String::new(),
                description: transform
                    .map(|transform| transform.shared.description.clone())
                    .unwrap_or_default(),
                transform: String::new(),
                outputs: transform
                    .map(|_| definition.outputs(name).into_iter().map(str::to_owned).collect())
                    .unwrap_or_default(),
                connection: String::new(),
                snapshot: None,
                checks: Vec::new(),
                last: last.get(name).cloned(),
            });
        }

        Ok(states)
    }
}

/// The word for what a dataset holds.
pub fn holds(kind: Holds) -> String {
    match kind {
        Holds::Table => "table",
        Holds::Model => "model",
        Holds::Evaluation => "evaluation",
    }
    .to_owned()
}

impl crate::models::SnapshotKind {
    pub fn holds(self) -> Holds {
        match self {
            Self::Table => Holds::Table,
            Self::Model => Holds::Model,
            Self::Evaluation => Holds::Evaluation,
        }
    }
}
