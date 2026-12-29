use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::flow::flow_files;
use datenstrecke_engine::{Refusal, check};

use super::options::Options;

#[derive(Args)]
pub struct Check {
    /// Print everything that was found out, as JSON
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    options: Options,
}

impl Check {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let workspace = self.options.workspace()?;
        let found = check::project(&workspace, true);
        let broken = found
            .diagnostics
            .iter()
            .any(datenstrecke_engine::project::Diagnostic::is_error);

        if self.json {
            println!("{}", serde_json::to_string(&found).unwrap_or_default());
        } else {
            for item in &found.diagnostics {
                println!("{item}");
            }
        }

        if broken {
            return Ok(ExitCode::from(2));
        }

        if !self.json {
            let project = &workspace.project;
            let (datasets, transforms) = (project.datasets().len(), project.transforms().len());
            println!(
                "ok      {datasets} datasets and {transforms} transforms in {} flows",
                flow_files(&project.files).count()
            );
        }

        Ok(ExitCode::SUCCESS)
    }
}
