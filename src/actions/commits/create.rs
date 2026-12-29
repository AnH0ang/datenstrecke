use std::collections::HashMap;

use serde::Serialize;

use super::validate::validate;
use super::{formatted, path_checked};
use crate::models::{Project, User};
use crate::services::git::{Author, Changes, MAIN, Repository};
use crate::services::{blocking, engine};
use crate::support::{Detail, Problem};

/// The new text of a file, or none for a file that goes.
pub struct Edit {
    pub path: String,
    pub content: Option<String>,
    /// The hash of the version that the edit started from. A new file has none.
    pub base_hash: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct Committed {
    /// The newest commit of the branch.
    commit: String,
    /// Whether it is a new one. The same text again makes none.
    changed: bool,
    files: Vec<Written>,
}

/// A file as it is now, which can differ from what was sent.
#[derive(Debug, Serialize)]
struct Written {
    path: String,
    hash: Option<String>,
    content: Option<String>,
}

/// Commits edits to a branch, if all of them are valid and none is based on an old version.
pub async fn create(
    project: &Project,
    branch: String,
    message: &str,
    edits: Vec<Edit>,
    actor: &User,
) -> laravel::Result<Committed> {
    if branch == MAIN {
        let message = "main changes only through a publish. Edit on a branch";

        return Err(Problem::new("protected_branch", message).into());
    }

    let (slug, author) = (project.slug.clone(), Author::from(actor));
    let message = match message.trim() {
        "" => "Edit files".to_owned(),
        message => message.to_owned(),
    };

    blocking(move || {
        let repository = Repository::open(&slug)?;
        let head = repository.commit_id(&branch)?;
        let known = repository.hashes(&head, edits.iter().map(|edit| edit.path.as_str()))?;
        fresh(&edits, &known, &branch)?;
        let mut changes = Changes::new();

        for Edit { path, content, .. } in edits {
            // What is not there needs no deletion.
            if content.is_some() || known.contains_key(&path) {
                let content = content.map(|text| formatted(&path, text)).transpose()?;
                changes.insert(path, content);
            }
        }

        let before = engine::texts(&slug, &head)?;
        validate(&before, &changes)?;
        let commit = repository.write(&branch, &changes, &message, &author, Some(&head))?;
        let (is_new, commit) = (commit.is_some(), commit.unwrap_or(head));
        let mut hashes = repository.hashes(&commit, changes.keys().map(String::as_str))?;
        let files = changes
            .iter()
            .map(|(path, content)| Written {
                path: path.clone(),
                hash: hashes.remove(path),
                content: content.clone(),
            })
            .collect();

        Ok(Committed {
            commit,
            changed: is_new,
            files,
        })
    })
    .await
}

/// Refuses edits of versions that are no longer the newest ones, and names every file that has to be merged first.
fn fresh(edits: &[Edit], known: &HashMap<String, String>, branch: &str) -> Result<(), Problem> {
    for edit in edits {
        path_checked(&edit.path)?;
    }

    let mut stale = edits
        .iter()
        .filter(|edit| known.get(edit.path.as_str()) != edit.base_hash.as_ref())
        .map(|edit| edit.path.clone())
        .peekable();
    let Some(first) = stale.peek() else { return Ok(()) };
    let message = format!("{first} has a newer version on {branch}. Merge it into your edit");
    let details = stale.map(|path| Detail::new("stale_file", path, "files".to_owned()));

    Err(Problem::conflict("stale_file", message).with_details(details))
}
