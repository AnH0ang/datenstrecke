use laravel::http::client;
use laravel::mail::{self, Message};
use laravel::model::update;
use laravel::prelude::*;
use laravel::queue::{Queueable, job};
use serde_json::{Value, json};

use crate::models::{Channel, ChannelKind};

/// Sends one message to a channel. A failure is shown at the channel and never fails a run.
#[derive(Queueable)]
pub struct SendNotice {
    pub channel: Channel,
    pub title: String,
    pub text: String,
    pub event: Value,
}

#[job(name = "channels.send", timeout = 30.seconds())]
impl SendNotice {
    async fn handle(self) -> laravel::Result<()> {
        let failure = match self.send().await {
            Ok(()) => String::new(),
            Err(error) => {
                tracing::warn!(channel = self.channel.name, "channel failed: {error}");
                error.to_string().chars().take(500).collect()
            }
        };
        let mut channel = self.channel;
        update!(channel {
            sent_at: laravel::now(),
            send_error: failure
        })
        .await?;

        Ok(())
    }
}

impl SendNotice {
    async fn send(&self) -> laravel::Result<()> {
        let mut body = match self.channel.kind {
            ChannelKind::Email => {
                let message = Message::new().subject(&self.title).text(&self.text);
                mail::to(&self.channel.target).send(message).await?;

                return Ok(());
            }
            ChannelKind::Slack => json!({ "text": format!("*{}*\n{}", self.title, self.text) }),
            ChannelKind::Webhook => json!({ "title": self.title, "text": self.text }),
        };

        if let (ChannelKind::Webhook, Value::Object(event), Value::Object(body)) =
            (self.channel.kind, &self.event, &mut body)
        {
            body.extend(event.clone());
        }

        let address = self.channel.url.as_ref().or_abort(404)?;
        let response = client::post(address.as_str())
            .timeout(10.seconds())
            .json(body)
            .await
            .map_err(|_| {
                // The error of the client names the address, and the address of a webhook is its password.
                laravel::Error::msg("The channel cannot be reached")
            })?;

        if !response.status().is_success() {
            return Err(laravel::Error::msg(format!(
                "The channel answered {}",
                response.status()
            )));
        }

        Ok(())
    }
}
