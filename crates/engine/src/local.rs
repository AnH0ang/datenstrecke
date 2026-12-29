//! A project folder on a laptop or in CI: its bindings, pointers and snapshots live in the folder.

use std::collections::{BTreeSet, HashMap};
use std::path::{Path, PathBuf};
use std::sync::Arc;

use indexmap::IndexMap;
use serde_json::Value;

use crate::Refusal;
use crate::connections::Connection;
use crate::document::Document;
use crate::expression::Context;
use crate::flow::{Files, MANIFEST};
use crate::project::Project;
use crate::python::Python;
use crate::storage::Storage;
use crate::store::{Manifest, Store};
use crate::workspace::{Connections, Workspace};

const BINDINGS: &str = "connections.yaml";
const SKIPPED: [&str; 5] = [".git", ".venv", ".datenstrecke", "node_modules", "__pycache__"];
const TEXT: [&str; 10] = ["yaml", "yml", "py", "toml", "lock", "md", "txt", "sql", "json", "csv"];

fn failed(path: &Path, error: impl std::fmt::Display) -> Refusal {
    Refusal::new(format!("{}: {error}", path.display()))
}

/// Every text file of a project folder.
pub fn files_read(root: &Path) -> Result<Files, Refusal> {
    fn walk(root: &Path, folder: &Path, files: &mut Files) -> Result<(), Refusal> {
        for entry in std::fs::read_dir(folder).map_err(|error| failed(folder, error))? {
            let path = entry.map_err(|error| failed(folder, error))?.path();
            let name = path.file_name().unwrap_or_default().to_string_lossy().into_owned();

            if SKIPPED.contains(&name.as_str()) {
                continue;
            }

            if path.is_dir() {
                walk(root, &path, files)?;
            } else if name == ".gitignore"
                || path
                    .extension()
                    .is_some_and(|extension| TEXT.iter().any(|known| extension == *known))
            {
                let content = std::fs::read(&path).map_err(|error| failed(&path, error))?;
                let parts = path.strip_prefix(root).unwrap_or(&path).components();
                let below: Vec<_> = parts.map(|part| part.as_os_str().to_string_lossy()).collect();
                files.insert(below.join("/"), String::from_utf8_lossy(&content).into_owned());
            }
        }

        Ok(())
    }

    let mut files = Files::new();
    walk(root, root, &mut files)?;

    Ok(files)
}

/// The folder of the project that a path lies in.
pub fn root_find(start: &Path) -> Result<PathBuf, Refusal> {
    let start = start.canonicalize().map_err(|error| failed(start, error))?;
    let found = start.ancestors().find(|folder| folder.join(MANIFEST).exists());

    found
        .map(Path::to_path_buf)
        .ok_or_else(|| Refusal::new(format!("No {MANIFEST} in {} or above it", start.display())))
}

#[derive(Clone, Debug)]
pub struct LocalProject {
    root: PathBuf,
    environment: String,
}

impl LocalProject {
    pub fn open(folder: &Path, environment: &str) -> Result<Self, Refusal> {
        Ok(Self {
            root: root_find(folder)?,
            environment: environment.to_owned(),
        })
    }

    pub fn root(&self) -> &Path {
        &self.root
    }

    /// Where everything goes that belongs to this machine.
    pub fn state(&self) -> PathBuf {
        self.root.join(".datenstrecke")
    }

    fn pointers(&self) -> PathBuf {
        self.state()
            .join("pointers")
            .join(format!("{}.json", self.environment.replace('/', "__")))
    }

    pub fn load(&self) -> Result<Project, Refusal> {
        Ok(Project::load(Arc::new(files_read(&self.root)?)))
    }

    pub fn workspace(
        &self,
        run_date: &str,
        params: &IndexMap<String, Value>,
        python: Arc<dyn Python>,
    ) -> Result<Workspace, Refusal> {
        let project = Arc::new(self.load()?);
        let params = match &project.manifest {
            Some(manifest) => manifest.values(&self.environment, params)?,
            None => IndexMap::new(),
        };
        let context = Context {
            run_date: run_date.to_owned(),
            environment: self.environment.clone(),
            params,
        };

        Ok(Workspace {
            connections: Arc::new(self.connections()?),
            current: self.current()?,
            ..Workspace::new(project, context, self.store(), python)
        })
    }

    pub fn store(&self) -> Store {
        let name = self.root.file_name().unwrap_or_default().to_string_lossy();

        Store::new(Storage::disk(self.state().join("store")).within(&name))
    }

    pub fn environment(&self) -> &str {
        &self.environment
    }

    /// The current snapshot of a dataset.
    pub fn snapshot(&self, dataset: &str) -> Result<Arc<Manifest>, Refusal> {
        let found = match self.current()?.get(dataset) {
            Some(fingerprint) => self.store().manifest(dataset, fingerprint)?,
            None => None,
        };

        found.ok_or_else(|| {
            let message = format!("{dataset} has no snapshot in {}. Build it first", self.environment);
            Refusal::new(message).with_code("no_snapshot")
        })
    }

    /// The bindings for local runs. The server has its own and does not read this file.
    fn connections(&self) -> Result<Connections, Refusal> {
        let path = self.root.join(BINDINGS);
        let folder = |below: &str| Value::String(self.root.join(below).to_string_lossy().into_owned());
        let built_in = serde_json::json!({ "type": "local", "root": folder("data") });
        let mut given = vec![("project".to_owned(), built_in)];

        if path.exists() {
            let text = std::fs::read_to_string(&path).map_err(|error| failed(&path, error))?;
            let document = Document::parse(&text)
                .map_err(|error| Refusal::new(format!("{BINDINGS}:{}: {}", error.line, error.message)))?;

            if let Value::Object(entries) = document.value() {
                given.extend(entries);
            }
        }

        let mut found = Connections::new();

        for (name, mut value) in given {
            for item in value.as_object_mut().into_iter().flat_map(serde_json::Map::values_mut) {
                secret_fill(item)?;
            }

            if value["type"] == "local" {
                value["root"] = folder(value["root"].as_str().unwrap_or_default());
            } else if let Some(below) = value["url"].as_str().and_then(|url| url.strip_prefix("sqlite:///")) {
                // Three slashes lead to a path in the project folder, and four to one from the root of the disk.
                value["url"] = format!("sqlite:///{}", self.root.join(below).display()).into();
            }

            let connection = Connection::parse(&value).map_err(|errors| {
                let first = errors.into_iter().next().map(|error| error.message).unwrap_or_default();
                Refusal::new(format!("{BINDINGS}: {name}: {first}"))
            })?;
            found.insert(name, connection);
        }

        Ok(found)
    }

    pub fn current(&self) -> Result<HashMap<String, String>, Refusal> {
        let path = self.pointers();

        if !path.exists() {
            return Ok(HashMap::new());
        }

        let text = std::fs::read_to_string(&path).map_err(|error| failed(&path, error))?;

        serde_json::from_str(&text).map_err(|error| failed(&path, error))
    }

    /// Makes a snapshot the current one of its dataset.
    pub fn publish(&self, dataset: &str, fingerprint: &str) -> Result<(), Refusal> {
        let mut current = self.current()?;
        current.insert(dataset.to_owned(), fingerprint.to_owned());
        let names: BTreeSet<_> = current.iter().collect();
        let sorted: IndexMap<_, _> = names.into_iter().collect();
        let path = self.pointers();
        let content = serde_json::to_vec_pretty(&sorted).map_err(|error| failed(&path, error))?;

        Storage::disk(path.parent().unwrap_or(&path))
            .write(&path.file_name().unwrap_or_default().to_string_lossy(), content)
    }
}

/// `env:NAME` reads an environment variable, so no secret is written into the file.
fn secret_fill(value: &mut Value) -> Result<(), Refusal> {
    if let Some(name) = value.as_str().and_then(|text| text.strip_prefix("env:")) {
        let found = std::env::var(name)
            .map_err(|_| Refusal::new(format!("{BINDINGS} needs the environment variable {name}")))?;
        *value = found.into();
    }

    Ok(())
}
