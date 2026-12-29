//! The process that runs previews, checks and notebooks for the others.

use bytes::Bytes;
use laravel::crypt;
use laravel::http::client;
use laravel::prelude::*;
use laravel::time::{Span, Timestamp};
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};

use crate::support::{Problem, Reason};

/// The longest that one process waits for another. Whoever asked is usually told earlier, see `EngineConfig::patience`.
pub fn patience() -> Span {
    3.minutes()
}

/// Something on its way to that process. Nobody can read it or make one up without the key of the application, and
/// nobody can send an old one again.
#[derive(Serialize, Deserialize)]
struct Sent<T> {
    at: Timestamp,
    wanted: T,
}

/// Asks it for something and waits for the answer.
pub async fn send<T: Serialize>(address: &str, path: &str, wanted: T) -> laravel::Result<Bytes> {
    let sent = crypt::encrypt(Sent {
        at: laravel::now().timestamp(),
        wanted,
    })?;
    let response = client::post(format!("{address}{path}"))
        .body(sent, "text/plain")
        .accept_json()
        .timeout(patience())
        .await
        .map_err(|error| {
            tracing::error!("The runtime cannot be reached: {error}");
            Problem::unavailable(
                "runtime_offline",
                "Previews, checks and notebooks do not work, because their process is offline",
            )
        })?;
    let status = response.status();
    let content = response.bytes().clone();

    if status.is_success() {
        return Ok(content);
    }

    match serde_json::from_slice::<Reason>(&content) {
        Ok(reason) => Err(Problem::of(status, reason).into()),
        Err(_) => Err(laravel::Error::msg(format!("The runtime answered {status}"))),
    }
}

/// The other end of [`send`].
pub fn receive<T: DeserializeOwned>(sent: &str) -> laravel::Result<T> {
    let sent: Sent<T> = crypt::decrypt(sent).map_err(|_| laravel::abort(403))?;

    if sent.at < laravel::now().minus(1.minutes()).timestamp() {
        return Err(laravel::abort(403));
    }

    Ok(sent.wanted)
}
