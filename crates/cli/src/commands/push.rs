use std::collections::HashMap;
use std::path::PathBuf;
use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::local::{files_read, root_find};
use serde_json::json;

use super::options::project_key;
use super::remote::Remote;

/// Commit the files of this folder to a branch on the server.
#[derive(Args)]
pub struct Push {
    /// The branch on the server
    branch: String,
    #[arg(long, short, default_value = "Push from the command line")]
    message: String,
    /// The project folder
    #[arg(long, short = 'C', default_value = ".")]
    project: PathBuf,
    #[command(flatten)]
    remote: Remote,
}

impl Push {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let root = root_find(&self.project)?;
        let key = project_key(&root)?;
        let there = self
            .remote
            .get(&format!("projects/{key}/files?ref={}", encoded(&self.branch)))?;
        // The hash says which version of a file was changed, so that nobody's work is overwritten.
        let hashes: HashMap<_, _> = there["files"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|file| Some((file["path"].as_str()?, file["hash"].as_str()?)))
            .collect();
        let files: Vec<_> = files_read(&root)?
            .into_iter()
            .map(|(path, content)| json!({ "base_hash": hashes.get(path.as_str()), "path": path, "content": content }))
            .collect();
        let body = json!({ "branch": self.branch, "message": self.message, "files": files });
        let answer = self.remote.post(&format!("projects/{key}/commits"), &body)?;

        if answer["changed"] == true {
            let commit = answer["commit"].as_str().unwrap_or_default();
            println!("Committed {} to {}", commit.get(..7).unwrap_or(commit), self.branch);
        } else {
            println!("Nothing to push");
        }

        Ok(ExitCode::SUCCESS)
    }
}

/// A name as it stands in an address.
pub fn encoded(name: &str) -> String {
    let mut text = String::new();

    for byte in name.bytes() {
        if byte.is_ascii_alphanumeric() || b"-._~".contains(&byte) {
            text.push(char::from(byte));
        } else {
            text.push_str(&format!("%{byte:02X}"));
        }
    }

    text
}
