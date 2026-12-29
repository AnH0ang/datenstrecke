use std::path::PathBuf;
use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::flow::{MANIFEST, flow_files};
use datenstrecke_engine::formatting::format as formatted;
use datenstrecke_engine::local::{files_read, root_find};

/// Rewrite YAML files in the canonical style.
#[derive(Args)]
pub struct Fmt {
    /// Change nothing, and fail if a file would change
    #[arg(long)]
    check: bool,
    /// The project folder
    #[arg(long, short = 'C', default_value = ".")]
    project: PathBuf,
}

impl Fmt {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let root = root_find(&self.project)?;
        let files = files_read(&root)?;
        let mut changed = false;

        for path in std::iter::once(MANIFEST).chain(flow_files(&files)) {
            let better = formatted(&files[path]).map_err(|error| Refusal::new(format!("{path}: {error}")))?;

            if better == files[path] {
                continue;
            }

            changed = true;
            println!("  {} {path}", if self.check { "would change" } else { "formatted" });

            if !self.check {
                std::fs::write(root.join(path), better).map_err(|error| Refusal::new(format!("{path}: {error}")))?;
            }
        }

        Ok(if self.check && changed {
            ExitCode::from(1)
        } else {
            ExitCode::SUCCESS
        })
    }
}
