use std::net::IpAddr;

use laravel::ai::{Agent, PendingPrompt, ProviderOptions, ProviderTarget};
use laravel::config::ai::{Anthropic, OpenAiCompatible};
use laravel::http::client::reqwest::Url;
use serde_json::json;

use crate::config::AssistantLimits;
use crate::models::{LanguageModel, LanguageModelConfig, LanguageModelKind, LanguageModelSecrets};
use crate::support::Problem;

/// The address of Anthropic when none is given.
const ANTHROPIC: &str = "https://api.anthropic.com";

/// The API of Anthropic wants to know how long an answer may get. Every model that it still serves can write this much.
const LONGEST: u32 = 32_000;

/// Where clouds hand out the credentials of a server. No language model is there.
const METADATA: [&str; 4] = [
    "169.254.169.254",
    "fd00:ec2::254",
    "metadata.google.internal",
    "metadata",
];

/// What talks to a language model.
pub struct Provider {
    target: ProviderTarget,
    kind: LanguageModelKind,
    model: String,
    address: String,
    secrets: LanguageModelSecrets,
}

impl Provider {
    pub fn of(model: &LanguageModel) -> Result<Self, Problem> {
        Self::new(model.kind, &model.config, &model.secrets)
    }

    /// Checks the settings each time, because an installation can change its list of hosts.
    pub fn new(
        kind: LanguageModelKind,
        config: &LanguageModelConfig,
        secrets: &LanguageModelSecrets,
    ) -> Result<Self, Problem> {
        let address = match (kind, config.base_url.as_str()) {
            (LanguageModelKind::Anthropic, "") => ANTHROPIC,
            (LanguageModelKind::Openai, "") => return Err(invalid("base_url: Enter the address of the server")),
            (_, given) => given,
        };

        if kind == LanguageModelKind::Anthropic && secrets.api_key.is_empty() {
            return Err(invalid("api_key: The API of Anthropic needs a key"));
        }

        check(address)?;

        Ok(Self {
            target: target(kind, address, secrets),
            kind,
            model: config.model.clone(),
            address: address.to_owned(),
            secrets: secrets.clone(),
        })
    }

    /// Lets an agent use this language model.
    pub fn answers<A: Agent>(&self, prompt: PendingPrompt<A>) -> PendingPrompt<A> {
        let prompt = prompt.provider(self.target.clone()).model(self.model.as_str());

        match self.kind {
            LanguageModelKind::Openai => prompt,
            // The messages so far are the same in every step, and cost a tenth from the cache...
            LanguageModelKind::Anthropic => prompt.max_tokens(LONGEST).provider_options(ProviderOptions::new().set(
                "anthropic",
                "cache_control",
                json!({ "type": "ephemeral" }),
            )),
        }
    }

    /// The name of this model, so that its signed thoughts only go back to where they came from.
    pub fn name(&self) -> String {
        format!("{} {}", self.address, self.model)
    }

    /// What must never be told to anybody.
    pub fn secrets(&self) -> Vec<String> {
        [&self.secrets.api_key]
            .into_iter()
            .chain(self.secrets.headers.values())
            .filter(|secret| !secret.is_empty())
            .cloned()
            .collect()
    }
}

fn target(kind: LanguageModelKind, address: &str, secrets: &LanguageModelSecrets) -> ProviderTarget {
    match kind {
        LanguageModelKind::Openai => {
            let mut settings = OpenAiCompatible::new(address);
            settings.api_key = Some(secrets.api_key.clone()).filter(|key| !key.is_empty());
            settings.headers.clone_from(&secrets.headers);
            settings.into()
        }
        LanguageModelKind::Anthropic => {
            // People give the address without the version, as the libraries of Anthropic want it...
            let address = address.trim_end_matches('/');
            let address = address.strip_suffix("/v1").unwrap_or(address);
            let mut settings = Anthropic::with_api_key(&secrets.api_key).base_url(format!("{address}/v1"));
            settings.headers.clone_from(&secrets.headers);
            settings.into()
        }
    }
}

fn check(address: &str) -> Result<(), Problem> {
    let wrong = || invalid("The address starts with https:// or http://");
    let address = Url::parse(address).map_err(|_| wrong())?;
    let host = address
        .host_str()
        .filter(|_| matches!(address.scheme(), "http" | "https"))
        .ok_or_else(wrong)?
        .trim_matches(['[', ']']);
    let config = laravel::config();
    let limits = config.section::<AssistantLimits>();
    let mut hosts = limits
        .hosts
        .iter()
        .map(|host| host.trim())
        .filter(|host| !host.is_empty())
        .peekable();
    let allowed = if hosts.peek().is_none() {
        !is_metadata(host)
    } else {
        hosts.any(|allowed| allowed.eq_ignore_ascii_case(host))
    };

    if !allowed {
        return Err(invalid(format!("This installation does not allow models at {host}")));
    }

    Ok(())
}

/// Whether an address leads to the server itself or its cloud, and not to anything that somebody has set up.
fn is_metadata(host: &str) -> bool {
    let link_local = match host.parse() {
        Ok(IpAddr::V4(address)) => address.is_link_local() || address.is_unspecified(),
        Ok(IpAddr::V6(address)) => {
            address.is_unicast_link_local()
                || address.is_unspecified()
                || address.to_ipv4_mapped().is_some_and(|address| address.is_link_local())
        }
        Err(_) => false,
    };

    link_local || METADATA.contains(&host.trim_end_matches('.'))
}

fn invalid(message: impl Into<String>) -> Problem {
    Problem::new("invalid_model", message)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_credentials_of_a_cloud_are_out_of_reach() {
        for host in [
            "169.254.169.254",
            "::ffff:169.254.169.254",
            "fe80::1",
            "metadata.google.internal.",
        ] {
            assert!(is_metadata(host), "{host}");
        }
        for host in ["ollama", "localhost", "127.0.0.1", "10.0.0.7", "api.openai.com"] {
            assert!(!is_metadata(host), "{host}");
        }
    }
}
