use std::collections::{BTreeMap, HashMap};
use std::path::Path;

use laravel::str::Uuid;

use super::reason;
use crate::access::{Grants, Scope, branch_of};
use crate::models::NotebookSession;
use crate::services::git::{Author, Changes, MAIN, Repository};
use crate::services::notebooks::Folder;
use crate::services::{blocking, engine};
use crate::support::Problem;

/// Commits the notebooks that somebody changed in a session, on top of whatever the branch holds by now. Returns the
/// commit, or nothing if there were no changes. `project` and `owner` have to be loaded.
pub async fn keep(session: &NotebookSession, folder: &Folder) -> laravel::Result<String> {
    let branch = branch_of(&session.environment).to_owned();
    let allowed = branch != MAIN
        && Grants::of(&session.owner)
            .await?
            .allow(Scope::CodeWrite, &session.project.slug, &session.environment);
    let edited = Edited {
        slug: session.project.slug.clone(),
        branch,
        author: Author::from(&*session.owner),
        session: session.id,
        folder: folder.clone(),
    };

    blocking(move || {
        let (base, changed) = edited.changed()?;

        if changed.is_empty() {
            return Ok(String::new());
        }

        if !allowed {
            return Err(Problem::new("not_saved", "The changes were not saved").into());
        }

        edited.commit(&base, &changed).map_err(|error| {
            Problem::new("not_saved", format!("The changes were not saved: {}", reason(&error))).into()
        })
    })
    .await
}

struct Edited {
    slug: String,
    branch: String,
    author: Author,
    session: Uuid,
    folder: Folder,
}

impl Edited {
    /// The commit that the session began with, and the notebooks that are different now.
    fn changed(&self) -> laravel::Result<(String, BTreeMap<String, String>)> {
        let base = self.folder.commit().unwrap_or_default();
        let before = engine::texts(&self.slug, &base)?;
        let mut notebooks = self.folder.notebooks()?;
        notebooks.retain(|path, text| before.get(path) != Some(text));

        Ok((base, notebooks))
    }

    fn commit(&self, base: &str, changed: &BTreeMap<String, String>) -> laravel::Result<String> {
        let repository = Repository::open(&self.slug)?;
        let mut attempts = 0;

        loop {
            let head = repository.commit_id(&self.branch)?;
            let changes = self.merged(&repository, base, &head, changed)?;
            let names: Vec<_> = changes
                .keys()
                .filter_map(|path| Path::new(path).file_stem())
                .map(|name| name.to_string_lossy())
                .collect();
            let message = format!("Edit {} in a notebook session", names.join(", "));
            attempts += 1;

            match repository.write(&self.branch, &changes, &message, &self.author, Some(&head)) {
                // Somebody else has committed since the merge.
                Err(error) if attempts < 3 && matches!(error.downcast_ref(), Some(Problem::Conflict(_))) => {}
                written => return Ok(written?.unwrap_or(head)),
            }
        }
    }

    /// The changes on top of a newer commit. What cannot be merged goes to a file of its own.
    fn merged(
        &self,
        repository: &Repository,
        base: &str,
        head: &str,
        changed: &BTreeMap<String, String>,
    ) -> laravel::Result<Changes> {
        let hashes = |commit: &str| -> laravel::Result<HashMap<String, String>> {
            Ok(repository
                .files(commit)?
                .into_iter()
                .map(|file| (file.path, file.hash))
                .collect())
        };
        let (before, now) = (hashes(base)?, hashes(head)?);
        let mut changes = Changes::new();

        for (path, text) in changed {
            let old = before.get(path);

            if now.get(path).is_none_or(|hash| Some(hash) == old) {
                changes.insert(path.clone(), Some(text.clone()));
                continue;
            }

            let (theirs, _) = repository.text(head, path)?;
            let (merged, conflict) = repository.merge_texts(old.map(String::as_str), text, &theirs, path)?;

            if conflict {
                let id = self.session.to_string();
                let copy = format!("{}_{}.py", path.trim_end_matches(".py"), &id[id.len() - 6..]);
                changes.insert(copy, Some(text.clone()));
            } else {
                changes.insert(path.clone(), Some(merged));
            }
        }

        Ok(changes)
    }
}
