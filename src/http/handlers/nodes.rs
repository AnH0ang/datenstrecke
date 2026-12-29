use datenstrecke_engine::project::Project as Definition;
use datenstrecke_engine::transforms::DATA;
use indexmap::IndexMap;
use laravel::prelude::*;
use laravel::task;
use serde::Serialize;
use serde_json::{Value, json};

use crate::http::middleware::Environment;
use crate::http::resources::{CheckResource, NodeResource, SnapshotResource};
use crate::models::Project;
use crate::queries::Role;

#[derive(Serialize)]
pub struct Nodes {
    nodes: Vec<NodeResource>,
}

/// What an environment holds for every dataset and transform. Whether it is stale comes from the check.
pub async fn index(project: Project, Environment(environment): Environment) -> laravel::Result<Json<Nodes>> {
    let definition = project.definition(&environment).await?;
    let states = project.node_states(&environment, &definition).await?;

    Ok(Json(Nodes {
        nodes: states.into_iter().map(Into::into).collect(),
    }))
}

#[derive(Serialize)]
pub struct Dataset {
    state: NodeResource,
    /// The statistics of the current snapshot, column by column.
    columns: Value,
    /// Descriptions of columns.
    described: IndexMap<String, String>,
    history: Vec<SnapshotResource>,
    check_history: Vec<CheckResource>,
    /// Datasets that it comes from.
    upstream: Vec<String>,
    /// Datasets that come from it.
    downstream: Vec<String>,
    /// Where an external dataset lives.
    place: Option<Value>,
    /// The label column of a model that is trained on it, directly or further down.
    target: String,
    report: Value,
}

/// One dataset: its current snapshot with statistics, its history, its checks and its lineage.
pub async fn show(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
) -> laravel::Result<Json<Dataset>> {
    let definition = project.definition(&environment).await?;
    let spec = definition.datasets().get(&node).or_abort(404)?;
    let state = project.node_states(&environment, &definition).await?.into_iter();
    let state = state
        .into_iter()
        .find(|state| state.role == Role::Dataset && state.node == node)
        .or_abort(404)?;
    let manifest = async {
        match &state.snapshot {
            Some(snapshot) => Ok(Some(snapshot.manifest().first_or_fail().await?.manifest)),
            None => laravel::Result::Ok(None),
        }
    };
    let history = project.snapshots_of(&environment, &node).limit(50);
    let (manifest, history, checks) = task::try_join!(
        manifest,
        history.get(),
        project.check_history(&environment, Some(&node), 30)
    )?;
    let (upstream, downstream) = (definition.ancestors(&node), definition.descendants(&node));
    let ordered = || {
        definition
            .order()
            .iter()
            .flat_map(|step| definition.outputs(step))
            .map(str::to_owned)
    };
    let downstream: Vec<_> = ordered().filter(|dataset| downstream.contains(dataset)).collect();
    let manifest = manifest.unwrap_or_default();
    let place = spec.external().then(|| {
        json!({
            "connection": spec.place.connection,
            "target": spec.place.path.as_deref().or(spec.place.table.as_deref()).unwrap_or("query"),
            "mode": spec.place.mode,
            "written": definition.origin(&node).is_some(),
        })
    });

    Ok(Json(Dataset {
        columns: manifest["output"]["columns"]
            .as_array()
            .map_or_else(|| json!([]), |columns| json!(columns)),
        report: manifest["report"].clone(),
        described: spec.columns.clone(),
        history: history.iter().map(Into::into).collect(),
        check_history: checks.into_iter().map(Into::into).collect(),
        upstream: ordered().filter(|dataset| upstream.contains(dataset)).collect(),
        target: target(&definition, &node, &downstream),
        downstream,
        place,
        state: state.into(),
    }))
}

/// The label column of the first model that is trained on one of the datasets.
fn target(definition: &Definition, node: &String, downstream: &[String]) -> String {
    let learns = |dataset: &String| dataset == node || downstream.contains(dataset);
    let mut trained = definition
        .transforms()
        .values()
        .filter(|transform| transform.inputs().get(DATA).is_some_and(learns));

    trained
        .find_map(|transform| transform.target().map(str::to_owned))
        .unwrap_or_default()
}
