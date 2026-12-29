use laravel::db;
use laravel::model::update;
use laravel::str::Uuid;

use crate::models::{ChatPart, Conversation};

/// Adds what the assistant has written to its message.
///
/// A conversation that was deleted meanwhile stays deleted, and an answer that was dropped for a new one stays away.
pub async fn keep(conversation: Uuid, answer: &str, parts: Vec<ChatPart>) -> laravel::Result<()> {
    if parts.is_empty() {
        return Ok(());
    }

    db::transaction(async |_| {
        let known = Conversation::query()
            .filter(Conversation::id.eq(conversation))
            .lock_for_update()
            .first()
            .await?;
        let Some(mut known) = known else {
            return Ok(());
        };
        let mut messages = known.messages.to_vec();

        if let Some(message) = messages.iter_mut().find(|message| message.id == answer) {
            message.parts.extend(parts);
            update!(known { messages }).await?;
        }

        Ok(())
    })
    .await
}
