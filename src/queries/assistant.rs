use laravel::str::Uuid;

use crate::models::{Conversation, LanguageModel, Project, User};

impl Project {
    pub async fn language_model(&self, name: &str) -> laravel::Result<LanguageModel> {
        self.language_models()
            .filter(LanguageModel::name.eq(name))
            .first_or_fail()
            .await
    }

    /// The conversation that somebody goes on with, also in another browser.
    pub async fn latest_conversation(&self, person: &User) -> laravel::Result<Option<Conversation>> {
        self.conversations()
            .filter(Conversation::user_id.eq(person.id))
            .order_by(Conversation::updated_at.desc())
            .first()
            .await
    }

    /// Nobody finds the conversation of somebody else.
    pub async fn conversation(&self, person: &User, id: Uuid) -> laravel::Result<Conversation> {
        self.conversations()
            .filter(Conversation::user_id.eq(person.id) & Conversation::id.eq(id))
            .first_or_fail()
            .await
    }
}
