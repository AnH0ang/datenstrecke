use datenstrecke_engine::flow::{MANIFEST, flow_files};
use laravel::prelude::*;
use serde::Serialize;

use super::files::Text;
use super::graph::Reference;
use crate::models::Project;
use crate::services::git::Repository;
use crate::services::{blocking, engine};

#[derive(Serialize)]
pub struct FlowFiles {
    commit: String,
    files: Vec<Text>,
}

/// The text of the manifest and of every flow at once: what the editor opens.
pub async fn index(project: Project, Query(reference): Query<Reference>) -> laravel::Result<Json<FlowFiles>> {
    let found = blocking(move || {
        let repository = Repository::open(&project.slug)?;
        let commit = repository.commit_id(&reference.name())?;
        let texts = engine::texts(&project.slug, &commit)?;
        let paths: Vec<_> = std::iter::once(MANIFEST).chain(flow_files(&texts)).collect();
        let mut hashes = repository.hashes(&commit, paths.iter().copied())?;
        let files = paths
            .into_iter()
            .filter_map(|path| {
                Some(Text {
                    path: path.to_owned(),
                    hash: hashes.remove(path)?,
                    content: texts.get(path)?.clone(),
                })
            })
            .collect();

        Ok(FlowFiles { commit, files })
    });

    Ok(Json(found.await?))
}
