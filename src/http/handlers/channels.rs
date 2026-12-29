use laravel::http::NoContent;
use laravel::prelude::*;
use serde::Serialize;
use serde_json::json;

use crate::actions::connections::NewChannel;
use crate::http::middleware::Caller;
use crate::jobs::SendNotice;
use crate::models::{Channel, ChannelKind, Project};

#[derive(Serialize)]
pub struct Channels {
    channels: Vec<Channel>,
}

/// Where the notifications of a project can go, and how the last message to each channel ended.
pub async fn index(project: Project) -> laravel::Result<Json<Channels>> {
    let channels = project.channels().order_by(Channel::name).get().await?;

    Ok(Json(Channels { channels }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct SetChannel {
    kind: ChannelKind,
    /// An e-mail address.
    #[serde(default)]
    #[validate(max_length(500))]
    target: String,
    #[serde(default)]
    #[validate(max_length(2000))]
    url: String,
}

/// Creates or changes a channel for notifications. The address of a webhook keeps its value when it is left out.
pub async fn update(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    Valid(input): Valid<SetChannel>,
) -> laravel::Result<Json<Channel>> {
    let channel = NewChannel {
        name,
        kind: input.kind,
        target: input.target,
        url: input.url,
    };

    Ok(Json(channel.save(&project).await?))
}

/// Deletes a channel. A manifest that still names it is no error, and the notifications to it end.
pub async fn destroy(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<NoContent> {
    find(&project, &name).await?.delete().await?;

    Ok(NoContent)
}

/// Sends a test message to a channel. When that fails, `send_error` in the answer says why.
pub async fn test(
    project: Project,
    Params((_, name)): Params<(String, String)>,
    caller: Caller,
) -> laravel::Result<Json<Channel>> {
    let mut channel = find(&project, &name).await?;
    let notice = SendNotice {
        channel: channel.clone(),
        title: format!("{}: test message", project.slug),
        text: format!("{} sent a test message from datenstrecke", caller.user.label()),
        event: json!({ "event": "test" }),
    };
    // Whoever tests a channel waits for the result, so this does not go to a worker...
    notice.dispatch_sync().await?;
    channel.refresh().await?;

    Ok(Json(channel))
}

async fn find(project: &Project, name: &str) -> laravel::Result<Channel> {
    project.channels().filter(Channel::name.eq(name)).first_or_fail().await
}
