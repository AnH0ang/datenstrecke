//! Immutable snapshots in a folder or in a bucket. A snapshot exists once its manifest exists.

mod manifest;
mod statistics;

use std::io::Cursor;
use std::sync::Arc;

use indexmap::IndexMap;
use moka::sync::Cache;
use polars::prelude::*;
use rayon::prelude::*;

pub use manifest::{Manifest, Output, Parts};
pub use statistics::{Bin, ColumnStats, statistics};

use crate::Refusal;
use crate::checks::CheckResult;
use crate::connections::sink_parquet;
use crate::storage::Storage;

/// The snapshots of one project.
#[derive(Clone, Debug)]
pub struct Store {
    files: Storage,
    /// Manifests never change once they are there, so each of them is read only once.
    known: Cache<(String, String), Arc<Manifest>>,
}

fn broken(error: &serde_json::Error) -> Refusal {
    Refusal::new(format!("The store holds a file that cannot be read: {error}")).with_code("storage")
}

impl Store {
    pub fn open(address: &str, options: &[(String, String)], project: &str) -> Result<Self, Refusal> {
        Ok(Self::new(Storage::open(address, options)?.within(project)))
    }

    pub fn new(files: Storage) -> Self {
        Self {
            files,
            known: Cache::new(20_000),
        }
    }

    pub const fn files(&self) -> &Storage {
        &self.files
    }

    /// The manifest of a snapshot, if the snapshot exists.
    pub fn manifest(&self, node: &str, fingerprint: &str) -> Result<Option<Arc<Manifest>>, Refusal> {
        let key = (node.to_owned(), fingerprint.to_owned());

        if let Some(known) = self.known.get(&key) {
            return Ok(Some(known));
        }

        let Some(found) = self.files.read(&format!("{node}/{fingerprint}/manifest.json"))? else {
            return Ok(None);
        };
        let manifest: Arc<Manifest> = Arc::new(serde_json::from_slice(&found).map_err(|error| broken(&error))?);
        self.known.insert(key, Arc::clone(&manifest));

        Ok(Some(manifest))
    }

    /// Reads many manifests at the same time, so that asking for each of them afterwards costs nothing.
    pub fn manifests<'a>(&self, wanted: impl IntoIterator<Item = (&'a str, &'a str)>) -> Result<(), Refusal> {
        let wanted: Vec<_> = wanted
            .into_iter()
            .filter(|(node, fingerprint)| {
                !self
                    .known
                    .contains_key(&((*node).to_owned(), (*fingerprint).to_owned()))
            })
            .collect();

        wanted
            .into_par_iter()
            .try_for_each(|(node, fingerprint)| self.manifest(node, fingerprint).map(|_| ()))
    }

    pub fn put(&self, manifest: Manifest) -> Result<Arc<Manifest>, Refusal> {
        let content = serde_json::to_vec(&manifest).map_err(|error| broken(&error))?;
        self.files
            .write(&format!("{}/manifest.json", manifest.folder()), content)?;
        let manifest = Arc::new(manifest);
        self.known.insert(
            (manifest.node.clone(), manifest.fingerprint.clone()),
            Arc::clone(&manifest),
        );

        Ok(manifest)
    }

    /// Deletes a snapshot with everything that belongs to it. The manifest goes first, so nobody finds a part of it.
    pub fn delete(&self, node: &str, fingerprint: &str) -> Result<(), Refusal> {
        self.known.invalidate(&(node.to_owned(), fingerprint.to_owned()));
        self.files.delete(&format!("{node}/{fingerprint}/manifest.json"))?;

        self.files.delete(&format!("{node}/{fingerprint}"))
    }

    /// Some of the rows that a model learned from. A version from before they were kept has none.
    pub fn sample(&self, manifest: &Manifest) -> Result<Option<DataFrame>, Refusal> {
        let found = self.files.read(&format!("{}/sample.parquet", manifest.folder()))?;

        Ok(found
            .map(|content| ParquetReader::new(Cursor::new(content)).finish())
            .transpose()?)
    }

    pub fn put_sample(&self, node: &str, fingerprint: &str, mut sample: DataFrame) -> Result<(), Refusal> {
        let mut content = Vec::new();
        ParquetWriter::new(&mut content).finish(&mut sample)?;

        self.files
            .write(&format!("{node}/{fingerprint}/sample.parquet"), content)
    }

    /// The results of the checks that ran on a snapshot, by their keys.
    pub fn checks(&self, node: &str, fingerprint: &str) -> Result<IndexMap<String, CheckResult>, Refusal> {
        let Some(found) = self.files.read(&format!("{node}/{fingerprint}/checks.json"))? else {
            return Ok(IndexMap::new());
        };
        let results: Vec<CheckResult> = serde_json::from_slice(&found).map_err(|error| broken(&error))?;

        Ok(results.into_iter().map(|result| (result.key.clone(), result)).collect())
    }

    pub fn put_checks(&self, node: &str, fingerprint: &str, results: &[CheckResult]) -> Result<(), Refusal> {
        let mut merged = self.checks(node, fingerprint)?;
        merged.extend(results.iter().map(|result| (result.key.clone(), result.clone())));
        let merged: Vec<_> = merged.into_values().collect();
        let content = serde_json::to_vec(&merged).map_err(|error| broken(&error))?;

        self.files.write(&format!("{node}/{fingerprint}/checks.json"), content)
    }

    pub fn scan(&self, manifest: &Manifest) -> Result<LazyFrame, Refusal> {
        let path = manifest.rows_path().ok_or_else(|| {
            Refusal::new(format!(
                "{} is {} and has no rows",
                manifest.node,
                manifest.kind.article()
            ))
        })?;
        let location = self.files.location(&path);

        Ok(LazyFrame::scan_parquet(
            location.path,
            ScanArgsParquet {
                cloud_options: location.options.map(|options| (*options).clone()),
                glob: false,
                ..Default::default()
            },
        )?)
    }

    /// Writes the rows of a snapshot. `attempt` makes the name of the file unique, so that two attempts do not meet.
    pub fn write_rows(
        &self,
        node: &str,
        fingerprint: &str,
        frame: LazyFrame,
        attempt: &str,
    ) -> Result<Output, Refusal> {
        let file = format!("data-{attempt}.parquet");
        let path = format!("{node}/{fingerprint}/{file}");

        if self.files.is_local() {
            self.files.prepare(&path)?;

            return self.describe(&self.files, &path, file.clone(), frame);
        }

        // The statistics read the rows several times, which costs little on this machine and much in a bucket.
        let folder = tempfile::tempdir().map_err(|error| Refusal::new(error.to_string()).with_code("storage"))?;
        let output = self.describe(&Storage::disk(folder.path()), &file, file.clone(), frame)?;
        self.files.upload(&folder.path().join(&file), &path)?;

        Ok(output)
    }

    #[expect(clippy::unused_self, reason = "it belongs to the writing above")]
    fn describe(&self, files: &Storage, path: &str, file: String, frame: LazyFrame) -> Result<Output, Refusal> {
        let location = files.location(path);
        sink_parquet(frame, location.clone())?;
        let written = LazyFrame::scan_parquet(
            location.path,
            ScanArgsParquet {
                glob: false,
                ..Default::default()
            },
        )?;
        let rows = written
            .clone()
            .select([len()])
            .collect()?
            .column("len")?
            .get(0)?
            .extract::<u64>()
            .unwrap_or_default();

        Ok(Output {
            file,
            rows,
            size: files.size(path)?,
            columns: statistics(&written, rows)?,
        })
    }
}
