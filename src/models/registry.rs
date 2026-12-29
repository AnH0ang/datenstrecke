use laravel::db::Json;
use laravel::model::{BelongsTo, model};
use laravel::str::Uuid;
use laravel::time::Timestamp;

use crate::models::User;

/// What people wrote about one version of a model. It goes when the version goes.
#[model]
pub struct ModelNote {
    pub id: Uuid,
    pub snapshot_id: Uuid,
    #[default]
    pub text: String,
    pub tags: Json<Vec<String>>,
    pub edited_by_id: Option<Uuid>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub edited_by: BelongsTo<Option<User>>,
}

/// What only a person can say about a model, whatever its version. The rest of its card is known already.
#[model]
pub struct ModelCard {
    pub id: Uuid,
    pub project_id: Uuid,
    pub node: String,
    #[default]
    pub purpose: String,
    #[default]
    pub limitations: String,
    #[default]
    pub contact: String,
    pub edited_by_id: Option<Uuid>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub edited_by: BelongsTo<Option<User>>,
}
