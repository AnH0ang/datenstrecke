use laravel::model::update;

use crate::access::PROD;
use crate::models::Project;

/// Copies the description from the manifest on `main`, so that a list of projects reads no repository.
pub async fn describe(project: &mut Project) -> laravel::Result<()> {
    let definition = project.definition(PROD).await?;
    let Some(manifest) = &definition.manifest else {
        return Ok(());
    };
    let description: String = manifest.description.chars().take(500).collect();

    if description != project.description {
        update!(project { description }).await?;
    }

    Ok(())
}
