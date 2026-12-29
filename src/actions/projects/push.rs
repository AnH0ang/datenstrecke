use laravel::model::update;

use crate::models::Project;
use crate::services::blocking;
use crate::services::git::Repository;

/// Copies the branches to the connected git host. A failure is shown in the settings and stops nothing.
pub async fn push(project: &mut Project) -> laravel::Result<()> {
    if project.remote_url.is_empty() {
        return Ok(());
    }

    let (slug, url) = (project.slug.clone(), project.remote_url.clone());
    let token = project.remote_token.clone();
    let failure = blocking(move || {
        let pushed = Repository::open(&slug)?.push(&url, token.as_deref().map(String::as_str));

        Ok(pushed.err().map(|error| error.message().to_owned()))
    })
    .await?;

    match failure {
        None => {
            update!(project {
                remote_synced_at: laravel::now(),
                remote_error: "",
            })
            .await?;
        }
        Some(message) => {
            tracing::warn!(project = project.slug, "push to the git host failed: {message}");
            let remote_error: String = message.chars().take(500).collect();
            update!(project { remote_error }).await?;
        }
    }

    Ok(())
}
