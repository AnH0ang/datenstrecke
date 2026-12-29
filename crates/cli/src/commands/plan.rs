use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::{Refusal, plan};
use jiff::Timestamp;

use super::options::Options;

#[derive(Args)]
pub struct Plan {
    /// Datasets, transforms or flows. None means everything
    targets: Vec<String>,
    /// Run the targets even if they are current
    #[arg(long)]
    force: bool,
    /// Print the plan as JSON
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    options: Options,
}

impl Plan {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let workspace = match self.options.valid()? {
            Ok(workspace) => workspace,
            Err(code) => return Ok(code),
        };
        let plan = plan::create(&workspace, &self.targets, self.force, Timestamp::now())?;

        if self.json {
            println!("{}", serde_json::to_string(&plan).unwrap_or_default());
            return Ok(ExitCode::SUCCESS);
        }

        for step in &plan.steps {
            let action = serde_json::to_value(step.action).unwrap_or_default();
            println!(
                "  {:<6} {:<18} {}  {}",
                action.as_str().unwrap_or_default(),
                step.node,
                step.fingerprint,
                step.reason
            );
        }

        Ok(ExitCode::SUCCESS)
    }
}
