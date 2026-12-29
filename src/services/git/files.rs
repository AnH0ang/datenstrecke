use std::collections::HashMap;
use std::path::Path;

use datenstrecke_engine::flow::Files;
use git2::{Blob, ObjectType, TreeWalkMode, TreeWalkResult};
use serde::Serialize;

use super::{Repository, failed};
use crate::support::Problem;

/// A text file that is larger is no source of a project.
const LARGEST: usize = 5 * 1024 * 1024;

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct File {
    pub path: String,
    pub hash: String,
    pub size: usize,
}

impl Repository {
    fn each_blob(&self, reference: &str, mut visit: impl FnMut(String, &Blob<'_>)) -> laravel::Result<()> {
        let tree = self.resolve(reference)?.tree().map_err(|error| failed(&error))?;
        tree.walk(TreeWalkMode::PreOrder, |folder, entry| {
            if entry.kind() == Some(ObjectType::Blob)
                && let Ok(blob) = self.git.find_blob(entry.id())
            {
                visit(
                    format!("{folder}{}", String::from_utf8_lossy(entry.name_bytes())),
                    &blob,
                );
            }

            TreeWalkResult::Ok
        })
        .map_err(|error| failed(&error))?;

        Ok(())
    }

    /// Every file, without reading any of them.
    pub fn files(&self, reference: &str) -> laravel::Result<Vec<File>> {
        let tree = self.resolve(reference)?.tree().map_err(|error| failed(&error))?;
        let objects = self.git.odb().map_err(|error| failed(&error))?;
        let mut found = Vec::new();
        tree.walk(TreeWalkMode::PreOrder, |folder, entry| {
            if entry.kind() == Some(ObjectType::Blob)
                && let Ok((size, _)) = objects.read_header(entry.id())
            {
                found.push(File {
                    path: format!("{folder}{}", String::from_utf8_lossy(entry.name_bytes())),
                    hash: entry.id().to_string(),
                    size,
                });
            }

            TreeWalkResult::Ok
        })
        .map_err(|error| failed(&error))?;

        Ok(found)
    }

    /// Every text file, as the engine wants a project.
    pub fn texts(&self, reference: &str) -> laravel::Result<Files> {
        let mut found = Files::new();
        self.each_blob(reference, |path, blob| {
            if !blob.is_binary() && blob.size() <= LARGEST {
                found.insert(path, String::from_utf8_lossy(blob.content()).into_owned());
            }
        })?;

        Ok(found)
    }

    /// The hashes of some files. One that is not there has none.
    pub fn hashes<'a>(
        &self,
        reference: &str,
        paths: impl IntoIterator<Item = &'a str>,
    ) -> laravel::Result<HashMap<String, String>> {
        let tree = self.resolve(reference)?.tree().map_err(|error| failed(&error))?;
        let hash_of = |path: &str| Some((path.to_owned(), tree.get_path(Path::new(path)).ok()?.id().to_string()));

        Ok(paths.into_iter().filter_map(hash_of).collect())
    }

    /// The text and the hash of one file.
    pub fn text(&self, reference: &str, path: &str) -> laravel::Result<(String, String)> {
        let tree = self.resolve(reference)?.tree().map_err(|error| failed(&error))?;
        let entry = tree
            .get_path(Path::new(path))
            .map_err(|_| Problem::missing("unknown_file", format!("No file {path} on {reference}")))?;
        let blob = entry
            .to_object(&self.git)
            .ok()
            .and_then(|object| object.into_blob().ok());
        let blob = blob
            .filter(|blob| !blob.is_binary())
            .ok_or_else(|| Problem::new("binary_file", format!("{path} is not a text file")))?;

        Ok((
            String::from_utf8_lossy(blob.content()).into_owned(),
            blob.id().to_string(),
        ))
    }

    /// Every file with its content as it is.
    pub(super) fn contents(&self, reference: &str) -> laravel::Result<Vec<(String, Vec<u8>)>> {
        let mut found = Vec::new();
        self.each_blob(reference, |path, blob| found.push((path, blob.content().to_vec())))?;

        Ok(found)
    }
}
