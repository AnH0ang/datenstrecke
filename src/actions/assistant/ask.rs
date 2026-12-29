use laravel::db;
use laravel::model::{create, update};
use laravel::str::Uuid;

use crate::ai::{Sent, take};
use crate::models::{ChatMessage, Conversation, Project, User};

/// A question that waits for its answer.
pub struct Question {
    /// Everything that was said so far.
    pub messages: Vec<ChatMessage>,
    /// The id of the message that the answer goes to.
    pub answer: String,
    /// Whether the answer begins there, and does not go on after a tool.
    pub is_new: bool,
}

/// Writes down what somebody has asked, or how the tools went that the assistant wanted. The first question starts the
/// conversation.
pub async fn ask(project: &Project, person: &User, id: Uuid, sent: Vec<Sent>) -> laravel::Result<Question> {
    db::transaction(async |_| {
        let known = Conversation::query()
            .filter(Conversation::id.eq(id))
            .lock_for_update()
            .first()
            .await?;

        // Nobody can write into the conversation of somebody else, or find out that there is one...
        if let Some(known) = &known {
            laravel::abort_unless(known.project_id == project.id && known.user_id == person.id, 404)?;
        }

        let mut messages = known.as_ref().map_or_default(|known| known.messages.to_vec());
        let answer = take(&mut messages, sent)?;
        let is_new = messages
            .iter()
            .any(|message| message.id == answer && message.parts.is_empty());

        match known {
            Some(mut known) => {
                update!(known { messages: &messages }).await?;
            }
            None => {
                create!(Conversation {
                    id,
                    project_id: project.id,
                    user_id: person.id,
                    messages: &messages,
                })
                .await?;
            }
        }

        Ok(Question {
            messages,
            answer,
            is_new,
        })
    })
    .await
}
