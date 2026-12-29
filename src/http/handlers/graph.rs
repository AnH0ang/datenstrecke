use datenstrecke_engine::project::Diagnostic;
use indexmap::{IndexMap, IndexSet};
use laravel::prelude::*;
use serde::Serialize;

use crate::models::Project;
use crate::queries::{Role, holds};
use crate::services::git::{MAIN, Repository};
use crate::services::{blocking, engine};

#[laravel::query]
pub struct Reference {
    /// A branch or a commit.
    #[default = MAIN.to_owned()]
    r#ref: String,
}

impl Reference {
    pub fn name(self) -> String {
        self.r#ref
    }
}

#[derive(Serialize)]
pub struct Graph {
    nodes: Vec<Node>,
    diagnostics: Vec<Diagnostic>,
}

#[derive(Serialize)]
struct Node {
    node: String,
    role: Role,
    flow: String,
    /// Of the transform, or of what writes the dataset.
    #[serde(rename = "type")]
    kind_of_step: String,
    /// Of a dataset: table, model or evaluation.
    kind: String,
    description: String,
    group: Option<String>,
    /// What a transform reads, or the transform that writes a dataset.
    needs: Vec<String>,
    columns: IndexMap<String, String>,
}

/// The datasets and transforms of a branch or commit, with the problems that show without looking at data.
pub async fn show(project: Project, Query(reference): Query<Reference>) -> laravel::Result<Json<Graph>> {
    let definition = blocking(move || {
        let commit = Repository::open(&project.slug)?.commit_id(&reference.name())?;

        engine::project(&project.slug, &commit)
    })
    .await?;
    let declared = definition
        .entries
        .iter()
        .filter(|(_, entry)| entry.section.name() == "transforms");
    let names: IndexSet<_> = definition
        .datasets()
        .keys()
        .chain(declared.map(|(name, _)| name))
        .collect();
    let nodes = names.into_iter().map(|name| {
        let (dataset, transform) = (definition.datasets().get(name), definition.transforms().get(name));
        let shared = transform.map(|transform| &transform.shared);

        Node {
            node: name.clone(),
            role: if dataset.is_some() {
                Role::Dataset
            } else {
                Role::Transform
            },
            flow: definition.file_of(name).to_owned(),
            kind_of_step: match dataset {
                Some(_) => definition.type_of(definition.step_of(name)).to_owned(),
                None => transform
                    .map(|transform| transform.tag().to_owned())
                    .unwrap_or_default(),
            },
            kind: dataset.map(|_| holds(definition.holds(name))).unwrap_or_default(),
            description: dataset
                .map(|dataset| &dataset.description)
                .or(shared.map(|shared| &shared.description))
                .cloned()
                .unwrap_or_default(),
            group: dataset
                .map(|dataset| &dataset.group)
                .or(shared.map(|shared| &shared.group))
                .cloned()
                .flatten(),
            needs: definition.needs(name).to_vec(),
            columns: dataset.map(|dataset| dataset.columns.clone()).unwrap_or_default(),
        }
    });

    Ok(Json(Graph {
        nodes: nodes.collect(),
        diagnostics: definition.diagnostics.clone(),
    }))
}
