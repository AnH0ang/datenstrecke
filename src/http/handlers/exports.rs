use std::path::PathBuf;

use datenstrecke_engine::export::{self, Ending};
use datenstrecke_engine::store::Manifest;
use laravel::http::{Download, File};
use laravel::prelude::*;
use serde::{Deserialize, Serialize};

use crate::http::middleware::Environment;
use crate::models::{Project, Snapshot};
use crate::services::{blocking, engine};
use crate::support::Problem;

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, Enum)]
#[serde(rename_all = "snake_case")]
pub enum FileType {
    #[default]
    Parquet,
    Csv,
    Xlsx,
}

#[laravel::query]
pub struct Wanted {
    #[default]
    file: FileType,
}

/// Downloads the current snapshot of a dataset as Parquet, CSV or Excel.
pub async fn show(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
    Query(Wanted { file }): Query<Wanted>,
) -> laravel::Result<Response> {
    let snapshot = project.current_snapshot(&environment, &node).await?;
    let snapshot = snapshot.filter(|snapshot| snapshot.rows.is_some()).ok_or_else(|| {
        Problem::new(
            "no_snapshot",
            format!("{node} has no snapshot in {environment}. Build it first"),
        )
    })?;
    let manifest = snapshot.whole().await?;

    match file {
        FileType::Parquet => stored(&project, &snapshot, &manifest).await,
        FileType::Csv => written(&project, manifest, Ending::Csv).await,
        FileType::Xlsx => written(&project, manifest, Ending::Xlsx).await,
    }
}

/// The file as it lies in the store. The fingerprint tells a client whether it has these rows already.
async fn stored(project: &Project, snapshot: &Snapshot, manifest: &Manifest) -> laravel::Result<Response> {
    let path = manifest.rows_path().or_abort(404)?;
    let store = engine::store(&engine::Shelf::from(project))?;
    let content = store.files().stream(&path).await.map_err(Problem::from)?;

    Ok(Download::try_stream(format!("{}.parquet", snapshot.node), content)
        .content_type(Ending::Parquet.media())
        .with_header("etag", format!("\"{}\"", snapshot.fingerprint))
        .into_response())
}

/// The rows in another format, as a file of its own that goes when it has been sent.
async fn written(project: &Project, manifest: Manifest, ending: Ending) -> laravel::Result<Response> {
    let (shelf, name) = (
        engine::Shelf::from(project),
        format!("{}.{}", manifest.node, ending.name()),
    );
    let path: PathBuf = blocking(move || {
        let file = tempfile::Builder::new()
            .prefix("datenstrecke-")
            .suffix(&format!(".{}", ending.name()))
            .tempfile()?;
        export::write(&engine::store(&shelf)?, &manifest, ending, file.path()).map_err(Problem::from)?;

        Ok(file.into_temp_path().keep()?)
    })
    .await?;
    let file = File::download(path).name(name).content_type(ending.media());

    Ok(file.delete_after_send().into_response())
}
