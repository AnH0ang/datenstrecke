use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use laravel::str::Uuid;

use crate::config::Paths;
use crate::services::git::Repository;

/// The files of one session: a copy of the project to work in, and a home for its processes.
#[derive(Clone, Debug)]
pub struct Folder(PathBuf);

impl Folder {
    pub fn of(session: Uuid) -> laravel::Result<Self> {
        let config = laravel::config();
        let sessions = config.section::<Paths>().environments.join("sessions");

        Ok(Self(std::path::absolute(sessions.join(session.to_string()))?))
    }

    pub fn path(&self) -> &Path {
        &self.0
    }

    /// Where processes keep what does not belong to the project.
    pub fn home(&self) -> PathBuf {
        self.0.join(".home")
    }

    /// Fills it with the files of a commit, and writes down which one it was.
    pub fn fill(&self, repository: &Repository, commit: &str) -> laravel::Result<()> {
        std::fs::create_dir_all(self.home())?;
        repository.export(commit, &self.0)?;

        Ok(std::fs::write(self.home().join("commit"), commit)?)
    }

    /// The commit that it was filled from, or nothing if it is not on this disk.
    pub fn commit(&self) -> Option<String> {
        std::fs::read_to_string(self.home().join("commit")).ok()
    }

    /// The notebooks as they are now, by their paths in the project.
    pub fn notebooks(&self) -> laravel::Result<BTreeMap<String, String>> {
        let mut found = BTreeMap::new();
        let mut folders = vec![self.0.join("notebooks")];

        while let Some(folder) = folders.pop().filter(|folder| folder.is_dir()) {
            for entry in std::fs::read_dir(folder)? {
                let (kind, path) = entry.map(|entry| (entry.file_type(), entry.path()))?;

                // A link could lead out of the project.
                match kind? {
                    // marimo keeps its own things there.
                    kind if kind.is_dir() && !path.ends_with("__marimo__") => folders.push(path),
                    kind if kind.is_file() && path.extension().is_some_and(|ending| ending == "py") => {
                        let text = String::from_utf8_lossy(&std::fs::read(&path)?).into_owned();
                        found.insert(path.strip_prefix(&self.0)?.to_string_lossy().into_owned(), text);
                    }
                    _ => {}
                }
            }
        }

        Ok(found)
    }

    pub fn remove(&self) -> laravel::Result<()> {
        match std::fs::remove_dir_all(&self.0) {
            Err(error) if error.kind() != std::io::ErrorKind::NotFound => Err(error.into()),
            _ => Ok(()),
        }
    }
}
