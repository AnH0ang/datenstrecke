use std::collections::{BTreeMap, HashSet};
use std::sync::Arc;

use datenstrecke_engine::flow::{MANIFEST, flow_files};
use datenstrecke_engine::project::Project;

use super::{project, texts};
use crate::services::git::Repository;
use crate::support::Problem;

/// Whether a file is code as a whole. A flow is not, although a python transform in it can hold some.
pub fn is_code(path: &str) -> bool {
    path != MANIFEST && !path.starts_with("flows/") && !path.starts_with("tests/")
}

/// Whether files that are put on top of the first ref bring code that none of the refs has. `None` deletes a file.
///
/// Code is a file of code, or the code of a python transform in a flow. Reading a project runs none of it.
pub fn brings_code(slug: &str, refs: &[&str], files: &BTreeMap<String, Option<String>>) -> laravel::Result<bool> {
    if files.is_empty() {
        return Ok(false);
    }

    let repository = Repository::open(slug)?;
    let commits = refs
        .iter()
        .map(|name| repository.commit_id(name))
        .collect::<laravel::Result<Vec<_>>>()?;
    let versions = commits
        .iter()
        .map(|commit| texts(slug, commit))
        .collect::<laravel::Result<Vec<_>>>()?;
    let changed = files.iter().filter(|(path, _)| is_code(path));

    for (path, text) in changed {
        if !versions.iter().any(|version| version.get(path) == text.as_ref()) {
            return Ok(true);
        }
    }

    let mut after = (*versions[0]).clone();

    for (path, text) in files {
        match text {
            Some(text) => _ = after.insert(path.clone(), text.clone()),
            None => _ = after.remove(path),
        }
    }

    let known = commits
        .iter()
        .map(|commit| project(slug, commit))
        .collect::<laravel::Result<Vec<_>>>()?;
    let known: HashSet<_> = known.iter().flat_map(|project| project.scripts()).collect();

    Ok(Project::load(Arc::new(after))
        .scripts()
        .any(|script| !known.contains(script)))
}

/// Unsaved text may replace flows and the manifest, never a file of code.
pub fn overrides(files: BTreeMap<String, String>) -> Result<BTreeMap<String, String>, Problem> {
    let flows: HashSet<_> = flow_files(&files.iter().map(|(path, text)| (path.clone(), text.clone())).collect())
        .map(str::to_owned)
        .collect();

    if files.keys().any(|path| path != MANIFEST && !flows.contains(path)) {
        return Err(Problem::new(
            "invalid_path",
            "Only flows and the manifest can be tried before they are saved",
        ));
    }

    Ok(files)
}
