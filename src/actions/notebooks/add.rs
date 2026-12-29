use crate::models::{Project, User};
use crate::services::blocking;
use crate::services::git::{Author, MAIN, Repository};
use crate::support::{Detail, Problem};

/// Commits a new notebook to a branch, and returns its path. One that is there already is not replaced.
pub async fn add(
    project: &Project,
    branch: &str,
    name: &str,
    text: String,
    message: &str,
    actor: &User,
) -> laravel::Result<String> {
    if branch == MAIN {
        let message = "main changes only through a publish. Edit on a branch";

        return Err(Problem::new("protected_branch", message).into());
    }

    let (slug, branch, message) = (project.slug.clone(), branch.to_owned(), message.to_owned());
    let (path, author) = (format!("notebooks/{name}.py"), Author::from(actor));

    blocking(move || {
        let repository = Repository::open(&slug)?;
        let head = repository.commit_id(&branch)?;

        if repository.files(&head)?.iter().any(|file| file.path == path) {
            let message = format!("{path} has a newer version on {branch}. Merge it into your edit");
            let detail = Detail::new("stale_file", path, "files".to_owned());

            return Err(Problem::conflict("stale_file", message).with_details([detail]).into());
        }

        let changes = [(path.clone(), Some(text))].into();
        repository.write(&branch, &changes, &message, &author, Some(&head))?;

        Ok(path)
    })
    .await
}
