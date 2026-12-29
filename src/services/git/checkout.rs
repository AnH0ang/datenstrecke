use std::path::{Path, PathBuf};

use super::{Repository, folder};

impl Repository {
    /// The files of a commit on the disk. A checkout is found by its commit and never changes.
    pub fn checkout(&self, commit: &str) -> laravel::Result<PathBuf> {
        let commit = self.commit_id(commit)?;
        let parent = folder().join("checkouts").join(&self.slug);
        let target = parent.join(&commit);

        if target.exists() {
            return Ok(target);
        }

        std::fs::create_dir_all(&parent)?;
        let draft = tempfile::Builder::new()
            .prefix(&format!("{commit}."))
            .tempdir_in(&parent)?;

        self.export(&commit, draft.path())?;

        match std::fs::rename(draft.path(), &target) {
            // What is left of the draft is its name.
            Ok(()) => _ = draft.keep(),
            // Another process was faster, and its files are the same.
            Err(_) if target.exists() => {}
            Err(error) => return Err(error.into()),
        }

        Ok(target)
    }

    /// Writes the files of a commit into a folder.
    pub fn export(&self, commit: &str, folder: &Path) -> laravel::Result<()> {
        for (path, content) in self.contents(commit)? {
            let file = folder.join(path);

            if let Some(folder) = file.parent() {
                std::fs::create_dir_all(folder)?;
            }

            std::fs::write(file, content)?;
        }

        Ok(())
    }
}
