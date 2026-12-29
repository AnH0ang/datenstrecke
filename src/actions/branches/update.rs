use std::collections::BTreeMap;

use crate::actions::commits::{formatted, path_checked};
use crate::models::{Project, User};
use crate::services::blocking;
use crate::services::git::{Author, MAIN, Merged, Repository};
use crate::support::{Detail, Problem};

/// Brings the newest `main` into a branch. `resolutions` are the texts of the files that both have changed.
pub async fn update(
    project: &Project,
    branch: String,
    resolutions: BTreeMap<String, String>,
    actor: &User,
) -> laravel::Result<String> {
    if branch == MAIN {
        return Err(Problem::new("protected_branch", "main is always up to date with itself").into());
    }

    if resolutions
        .values()
        .any(|text| text.contains("<<<<<<<") || text.contains(">>>>>>>"))
    {
        return Err(Problem::new("conflict", "Conflict markers are left in the text").into());
    }

    let (slug, author) = (project.slug.clone(), Author::from(actor));

    blocking(move || {
        let mut chosen = BTreeMap::new();

        for (path, text) in resolutions {
            path_checked(&path)?;
            let text = formatted(&path, text)?;
            chosen.insert(path, text);
        }

        let message = format!("Update {branch} from main");

        match Repository::open(&slug)?.merge(MAIN, &branch, &message, &author, &chosen)? {
            Merged::Done(commit) => Ok(commit),
            Merged::Conflicting(conflicts) => {
                let details = conflicts
                    .into_keys()
                    .map(|path| Detail::new("conflict", path, "resolutions".to_owned()));

                Err(Problem::conflict("conflict", "Both sides changed the same lines")
                    .with_details(details)
                    .into())
            }
        }
    })
    .await
}
