use indexmap::IndexMap;
use laravel::model::create;

use crate::models::{ModelNote, Snapshot, User};

/// Writes down what somebody thinks of a version. The same tag twice, or in other letters, counts once.
pub async fn annotate(snapshot: &Snapshot, text: &str, tags: &[String], actor: &User) -> laravel::Result<ModelNote> {
    let tags: IndexMap<_, _> = tags
        .iter()
        .map(|tag| tag.trim())
        .filter(|tag| !tag.is_empty())
        .map(|tag| (tag.to_lowercase(), tag.to_owned()))
        .collect();
    let note = create!(ModelNote {
        snapshot_id: snapshot.id,
        text: text.trim(),
        tags: tags.into_values().collect::<Vec<_>>(),
        edited_by_id: Some(actor.id),
    });

    ModelNote::update_or_create(ModelNote::snapshot_id.eq(snapshot.id), note).await
}
