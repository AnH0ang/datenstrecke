use datenstrecke_engine::document::Document;
use datenstrecke_engine::flow::MANIFEST;
use datenstrecke_engine::formatting;

use crate::support::Problem;

/// Refuses a path that leads out of the repository or into the folder of git.
pub fn path_checked(path: &str) -> Result<(), Problem> {
    let odd = path.is_empty()
        || path.starts_with('/')
        || path.contains('\\')
        || path.chars().count() > 300
        || path.split('/').any(|part| part == ".." || part == ".git");

    if odd {
        return Err(Problem::new("invalid_path", format!("'{path}' is not a valid path")));
    }

    Ok(())
}

/// Flows and the manifest are stored in one style, so that edits by hand and on the canvas give the same diffs.
pub fn formatted(path: &str, text: String) -> Result<String, Problem> {
    if path != MANIFEST && !path.starts_with("flows/") {
        return Ok(text);
    }

    Document::parse(&text)
        .map_err(|error| Problem::new("syntax", format!("{path}:{}: {}", error.line, error.message)))?;

    formatting::format(&text).map_err(|error| Problem::new("syntax", format!("{path}: {}", error.message)))
}
