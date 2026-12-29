use laravel::str::Uuid;
use serde::Serialize;

use crate::models::{ChatMessage, ChatPart, Conversation};

/// A conversation as the AI SDK of the Studio goes on with it. Before the first question it has no id.
#[derive(Clone, Debug, Default, Serialize)]
pub struct ConversationResource {
    pub id: Option<Uuid>,
    pub messages: Vec<ChatMessage>,
}

impl From<Conversation> for ConversationResource {
    fn from(conversation: Conversation) -> Self {
        let mut messages = conversation.messages.to_vec();
        // An answer that has not begun yet...
        messages.retain(|message| !message.parts.is_empty());

        for part in messages.iter_mut().flat_map(|message| &mut message.parts) {
            if let ChatPart::StepStart { replay } = part {
                *replay = None;
            }
        }

        Self {
            id: Some(conversation.id),
            messages,
        }
    }
}
