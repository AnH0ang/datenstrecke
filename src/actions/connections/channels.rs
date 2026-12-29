use http::Uri;
use laravel::model::create;

use super::check_name;
use crate::models::{Channel, ChannelKind, Project};
use crate::support::Problem;

/// Where notifications go. The address of a webhook is its password, so only its host is shown.
pub struct NewChannel {
    pub name: String,
    pub kind: ChannelKind,
    /// An e-mail address.
    pub target: String,
    /// The address of a webhook. Without one, the channel keeps the address that it has.
    pub url: String,
}

impl NewChannel {
    pub async fn save(self, project: &Project) -> laravel::Result<Channel> {
        check_name(&self.name)?;
        let old = project.channels().filter(Channel::name.eq(&self.name)).first().await?;
        let (target, url) = if self.kind == ChannelKind::Email {
            if !self.target.contains('@') {
                return Err(Problem::new("invalid_channel", "Give an e-mail address").into());
            }

            (self.target, None)
        } else {
            let kept = old.and_then(|old| old.url).map(|url| String::clone(&url));
            let address = Some(self.url)
                .filter(|url| !url.is_empty())
                .or(kept)
                .unwrap_or_default();
            let host =
                host_of(&address).ok_or_else(|| Problem::new("invalid_channel", "Give the address of the webhook"))?;

            (host, Some(address))
        };
        let channel = Channel::update_or_create(
            Channel::project_id.eq(project.id) & Channel::name.eq(&self.name),
            create!(Channel {
                kind: self.kind,
                target,
                url,
                ..
            }),
        )
        .await?;
        tracing::info!(project = project.slug, channel = channel.name, "channel saved");

        Ok(channel)
    }
}

fn host_of(address: &str) -> Option<String> {
    let parsed: Uri = address.parse().ok()?;

    matches!(parsed.scheme_str(), Some("http" | "https"))
        .then(|| parsed.host().filter(|host| !host.is_empty()).map(str::to_owned))
        .flatten()
}
