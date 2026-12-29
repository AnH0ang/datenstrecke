use laravel::model::create;

use crate::models::{ModelCard, Project, Snapshot, SnapshotKind, User};
use crate::support::Problem;

/// What only a person can say about a model.
pub struct Description {
    pub purpose: String,
    pub limitations: String,
    pub contact: String,
}

/// Writes the card of a model, whatever its version.
pub async fn describe(
    project: &Project,
    node: &str,
    description: Description,
    actor: &User,
) -> laravel::Result<ModelCard> {
    let trained = Snapshot::query()
        .filter(Snapshot::project_id.eq(project.id) & Snapshot::node.eq(node))
        .filter(Snapshot::kind.eq(SnapshotKind::Model))
        .exists()
        .await?;

    if !trained {
        return Err(Problem::new("not_a_model", format!("{node} is not a model that was trained")).into());
    }

    let card = create!(ModelCard {
        project_id: project.id,
        node,
        purpose: description.purpose.trim(),
        limitations: description.limitations.trim(),
        contact: description.contact.trim(),
        edited_by_id: Some(actor.id),
    });

    ModelCard::update_or_create(ModelCard::project_id.eq(project.id) & ModelCard::node.eq(node), card).await
}
