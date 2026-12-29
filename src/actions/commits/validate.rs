use std::sync::Arc;

use datenstrecke_engine::flow::{Files, MANIFEST};
use datenstrecke_engine::project::Project;

use crate::services::git::Changes;
use crate::support::{Detail, Problem};

const DEPENDENCIES: &str = "pyproject.toml";

/// Refuses errors in the files that are saved. An error in another file does not keep anybody from saving.
pub fn validate(before: &Files, changes: &Changes) -> Result<(), Problem> {
    let mut after = before.clone();

    for (path, text) in changes {
        match text {
            Some(text) => _ = after.insert(path.clone(), text.clone()),
            None => _ = after.remove(path),
        }
    }

    if !after.contains_key(MANIFEST) {
        return Err(Problem::new("no_manifest", format!("A project needs {MANIFEST}")));
    }

    let project = Project::load(Arc::new(after));
    let mut wrong = project.errors().filter(|error| changes.contains_key(&error.file));

    if let Some(first) = wrong.next() {
        let node = first.node.as_ref().map_or(String::new(), |node| format!("{node}: "));
        let others = wrong.take(19).map(|error| {
            let message = format!("{}:{}: {}", error.file, error.line, error.message);

            Detail::new(error.code.clone(), message, error.node.clone())
        });

        return Err(Problem::new(
            "invalid_definition",
            format!("{}:{}: {node}{}", first.file, first.line, first.message),
        )
        .with_details(others));
    }

    if let Some(Some(text)) = changes.get(DEPENDENCIES)
        && let Err(error) = text.parse::<toml_edit::DocumentMut>()
    {
        return Err(Problem::new("syntax", format!("{DEPENDENCIES}: {}", error.message())));
    }

    Ok(())
}
