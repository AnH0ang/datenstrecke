use std::time::Duration;

use clap::Args;
use datenstrecke_engine::Refusal;
use serde_json::Value;

/// Which server, and who asks.
#[derive(Args)]
pub struct Remote {
    /// Address of the server
    #[arg(long, env = "DATENSTRECKE_URL", default_value = "")]
    pub url: String,
    /// A token, `dst_…`
    #[arg(long, env = "DATENSTRECKE_TOKEN", default_value = "", hide_env_values = true)]
    pub token: String,
}

impl Remote {
    pub fn get(&self, path: &str) -> Result<Value, Refusal> {
        self.answer(
            Self::agent()
                .get(self.address(path))
                .header("Authorization", self.key())
                .call(),
        )
    }

    pub fn post(&self, path: &str, body: &Value) -> Result<Value, Refusal> {
        self.answer(
            Self::agent()
                .post(self.address(path))
                .header("Authorization", self.key())
                .send_json(body),
        )
    }

    fn agent() -> ureq::Agent {
        let settings = ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(60)));

        // What the server says about a refusal is in its body.
        settings.http_status_as_error(false).build().into()
    }

    fn address(&self, path: &str) -> String {
        format!("{}/api/v1/{path}", self.url.trim_end_matches('/'))
    }

    fn key(&self) -> String {
        format!("Bearer {}", self.token)
    }

    fn answer(&self, answer: Result<ureq::http::Response<ureq::Body>, ureq::Error>) -> Result<Value, Refusal> {
        let mut answer = answer.map_err(|error| Refusal::new(format!("Cannot reach {}: {error}", self.url)))?;
        let (status, body) = (answer.status(), answer.body_mut().read_json::<Value>());

        if status.is_success() {
            return body.map_err(|error| Refusal::new(format!("The server gave no answer that can be read: {error}")));
        }

        let reason = body.ok().and_then(|body| Some(body["message"].as_str()?.to_owned()));
        let reason = reason.unwrap_or_else(|| status.canonical_reason().unwrap_or_default().to_owned());

        Err(Refusal::new(format!(
            "The server answered {}: {reason}",
            status.as_u16()
        )))
    }
}
