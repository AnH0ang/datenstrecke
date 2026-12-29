use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::flow::Holds;
use datenstrecke_engine::questions;

use super::options::Options;

/// Print a query or sql transform as Polars code, or the training of a model as a notebook.
#[derive(Args)]
pub struct Export {
    /// A transform, or a model
    transform: String,
    #[command(flatten)]
    options: Options,
}

impl Export {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let workspace = match self.options.valid()? {
            Ok(workspace) => workspace,
            Err(code) => return Ok(code),
        };
        let (project, name) = (&workspace.project, &self.transform);

        if project.datasets().contains_key(name) && project.holds(name) == Holds::Model {
            let fingerprint = workspace.current.get(name).ok_or_else(|| {
                Refusal::new(format!(
                    "{name} has no version in {}. Build it first",
                    workspace.context.environment
                ))
            })?;
            let notebook = questions::notebook(&workspace, name, fingerprint)?;
            print!("{}", notebook.as_str().unwrap_or_default());

            return Ok(ExitCode::SUCCESS);
        }

        let transform = project
            .transforms()
            .get(name)
            .ok_or_else(|| Refusal::new(format!("No transform or model {name}")))?;
        print!("{}", transform.export(name, &workspace.context)?);

        Ok(ExitCode::SUCCESS)
    }
}
