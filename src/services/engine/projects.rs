use std::collections::BTreeMap;
use std::sync::{Arc, LazyLock};

use datenstrecke_engine::flow::Files;
use datenstrecke_engine::project::Project;
use moka::sync::Cache;

use crate::services::git::Repository;

/// A commit never changes, so neither do its files nor what they mean.
static TEXTS: LazyLock<Cache<(String, String), Arc<Files>>> = LazyLock::new(|| Cache::new(200));
static PROJECTS: LazyLock<Cache<(String, String), Arc<Project>>> = LazyLock::new(|| Cache::new(200));

/// The text files of a commit, by the whole id of the commit.
pub fn texts(slug: &str, commit: &str) -> laravel::Result<Arc<Files>> {
    let key = (slug.to_owned(), commit.to_owned());

    if let Some(known) = TEXTS.get(&key) {
        return Ok(known);
    }

    let found = Arc::new(Repository::open(slug)?.texts(commit)?);
    TEXTS.insert(key, Arc::clone(&found));

    Ok(found)
}

/// The project as a commit has it.
pub fn project(slug: &str, commit: &str) -> laravel::Result<Arc<Project>> {
    let key = (slug.to_owned(), commit.to_owned());

    if let Some(known) = PROJECTS.get(&key) {
        return Ok(known);
    }

    let found = Arc::new(Project::load(texts(slug, commit)?));
    PROJECTS.insert(key, Arc::clone(&found));

    Ok(found)
}

/// The project with some texts that nobody has committed yet.
pub fn project_with(slug: &str, commit: &str, overrides: &BTreeMap<String, String>) -> laravel::Result<Arc<Project>> {
    let known = texts(slug, commit)?;

    // Somebody who only looks sends the files as they are.
    if overrides.iter().all(|(path, text)| known.get(path) == Some(text)) {
        return project(slug, commit);
    }

    let mut files = (*known).clone();
    files.extend(overrides.clone());

    Ok(Arc::new(Project::load(Arc::new(files))))
}
