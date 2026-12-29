//! What every connection that holds files has in common. They differ in their address and credentials.

use globset::GlobBuilder;
use polars::prelude::LazyFrame;

use super::formats::Format;
use super::{Entry, EntryKind, remote};
use crate::Refusal;
use crate::flow::Place;
use crate::flow::place::{Format as FormatName, Mode};
use crate::hashing::digest;
use crate::python::Python;
use crate::storage::{Item, Storage};

pub trait Files: serde::Serialize {
    const TYPE: &'static str;

    fn address(&self) -> String;

    fn options(&self) -> Vec<(String, String)> {
        Vec::new()
    }

    fn storage(&self) -> Result<Storage, Refusal> {
        Storage::open(&self.address(), &self.options())
    }
}

fn path_of<'a, T: Files>(place: &'a Place, does: &str) -> Result<&'a str, Refusal> {
    let path = place
        .path
        .as_deref()
        .ok_or_else(|| Refusal::new(format!("A {} connection {does} a path", T::TYPE)).at("path"))?;

    if path.starts_with('/') || path.split('/').any(|part| part == "..") {
        return Err(Refusal::new(format!("{path} must stay inside the connection")).at("path"));
    }

    Ok(path)
}

/// Every file at a path or a pattern.
fn listing(storage: &Storage, path: &str) -> Result<Vec<Item>, Refusal> {
    let Some(sign) = path.find(['*', '?', '[']) else {
        return storage.find(path);
    };
    // Only the folder above the first sign has to be looked through.
    let folder = path[..sign].rsplit_once('/').map_or("", |(folder, _)| folder);
    let pattern = GlobBuilder::new(path)
        .literal_separator(true)
        .build()
        .map_err(|error| Refusal::new(error.to_string()).at("path"))?
        .compile_matcher();
    let mut found = storage.find(folder)?;
    found.retain(|item| pattern.is_match(&item.path));

    Ok(found)
}

pub fn scan<T: Files>(files: &T, place: &Place, python: &dyn Python) -> Result<LazyFrame, Refusal> {
    let path = path_of::<T>(place, "reads")?;
    let storage = files.storage()?;

    if listing(&storage, path)?.is_empty() {
        return Err(Refusal::new(format!("No file at {path}"))
            .at("path")
            .with_code("missing_source"));
    }

    match Format::of(path, place.format)? {
        Format::Native(format) => format.scan(&storage, path, &place.options).map_err(options_blame),
        Format::Remote => remote::scan(T::TYPE, files, place, python),
    }
}

pub fn sink<T: Files>(files: &T, frame: LazyFrame, place: &Place, python: &dyn Python) -> Result<(), Refusal> {
    let path = path_of::<T>(place, "writes to")?;

    match Format::of(path, place.format)? {
        Format::Remote if place.format == Some(FormatName::Delta) => remote::sink(T::TYPE, files, frame, place, python),
        Format::Remote => Err(Refusal::new("Files of this format can be read but not written").at("format")),
        Format::Native(_) if place.mode != Mode::Replace => {
            Err(Refusal::new(format!("{} needs a delta table", place.mode.name())).at("mode"))
        }
        Format::Native(format) => {
            let storage = files.storage()?;
            storage.prepare(path)?;

            format
                .sink(frame, &storage, path, &place.options)
                .map_err(options_blame)
        }
    }
}

fn options_blame(error: Refusal) -> Refusal {
    if error.code == "options" {
        error.at("options").with_code("invalid")
    } else {
        error
    }
}

pub fn state<T: Files>(files: &T, place: &Place, python: &dyn Python) -> Result<String, Refusal> {
    if place.format == Some(FormatName::Delta) {
        return remote::state(T::TYPE, files, place, python);
    }

    let path = path_of::<T>(place, "reads")?;
    let found: Vec<_> = listing(&files.storage()?, path)?
        .into_iter()
        .map(|item| (item.path, item.size, item.version))
        .collect();

    Ok(digest(&format!("{found:?}"), 8))
}

pub fn browse<T: Files>(files: &T, prefix: &str) -> Result<Vec<Entry>, Refusal> {
    let place = Place {
        path: Some(prefix.to_owned()),
        ..Place::default()
    };
    let path = path_of::<T>(&place, "reads")?.trim_end_matches('/');

    Ok(files
        .storage()?
        .list(path)?
        .into_iter()
        .map(|item| Entry {
            name: item.path.rsplit('/').next().unwrap_or_default().to_owned(),
            path: item.path,
            kind: if item.folder {
                EntryKind::Directory
            } else {
                EntryKind::File
            },
            size: (!item.folder).then_some(item.size),
        })
        .collect())
}

/// Every connection to files is a source in the same way.
macro_rules! file_source {
    ($type:ty) => {
        impl super::Source for $type {
            fn identity(&self) -> String {
                Self::identity(self)
            }

            fn scan(
                &self,
                place: &crate::flow::Place,
                python: &dyn crate::python::Python,
            ) -> Result<polars::prelude::LazyFrame, crate::Refusal> {
                super::files::scan(self, place, python)
            }

            fn sink(
                &self,
                frame: polars::prelude::LazyFrame,
                place: &crate::flow::Place,
                python: &dyn crate::python::Python,
            ) -> Result<(), crate::Refusal> {
                super::files::sink(self, frame, place, python)
            }

            fn state(
                &self,
                place: &crate::flow::Place,
                python: &dyn crate::python::Python,
            ) -> Result<String, crate::Refusal> {
                super::files::state(self, place, python)
            }

            fn browse(&self, prefix: &str, _: &dyn crate::python::Python) -> Result<Vec<super::Entry>, crate::Refusal> {
                super::files::browse(self, prefix)
            }
        }
    };
}

pub(super) use file_source;
