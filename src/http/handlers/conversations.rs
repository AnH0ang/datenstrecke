use laravel::http::NoContent;
use laravel::prelude::*;
use laravel::str::Uuid;

use crate::http::middleware::Caller;
use crate::http::resources::ConversationResource;
use crate::models::Project;

/// What the caller and the assistant said last, to go on with it.
pub async fn latest(project: Project, caller: Caller) -> laravel::Result<Json<ConversationResource>> {
    let latest = project.latest_conversation(&caller.user).await?;

    Ok(Json(latest.map_or_default(Into::into)))
}

/// Deletes a conversation of the caller with all of its messages.
pub async fn destroy(
    project: Project,
    Params((_, id)): Params<(String, Uuid)>,
    caller: Caller,
) -> laravel::Result<NoContent> {
    project.conversation(&caller.user, id).await?.delete().await?;

    Ok(NoContent)
}
