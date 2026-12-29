use std::path::PathBuf;
use std::process::{Command, ExitCode};

use clap::Args;
use datenstrecke_engine::Refusal;

use super::remote::Remote;
use crate::python::{beside, interpreter};

/// Serve the tools with which an AI agent works on a project of the server, on stdin and stdout.
#[derive(Args)]
pub struct Mcp {
    #[command(flatten)]
    remote: Remote,
}

impl Mcp {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        // The tools come with this program. The environment of the current folder may be one without them.
        let python = beside()
            .or_else(|| interpreter(&PathBuf::from(".")))
            .unwrap_or_else(|| PathBuf::from("python3"));
        let status = Command::new(&python)
            .args(["-m", "datenstrecke.mcp"])
            .env("DATENSTRECKE_URL", self.remote.url)
            .env("DATENSTRECKE_TOKEN", self.remote.token)
            .status()
            .map_err(|error| Refusal::new(format!("Python did not start: {}: {error}", python.display())))?;

        Ok(status
            .code()
            .and_then(|code| u8::try_from(code).ok())
            .map_or(ExitCode::from(1), ExitCode::from))
    }
}
