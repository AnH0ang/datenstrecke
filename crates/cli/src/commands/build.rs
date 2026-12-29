use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::run::{self, Status, StepResult};
use datenstrecke_engine::{Refusal, plan};
use jiff::Timestamp;

use super::options::{Options, project_key};
use super::push::encoded;
use super::remote::Remote;

#[derive(Args)]
pub struct Build {
    /// Datasets, transforms or flows. None means everything
    targets: Vec<String>,
    /// Run the targets even if they are current
    #[arg(long)]
    force: bool,
    /// Approve a dataset that waits for a person
    #[arg(long)]
    approve: Vec<String>,
    /// Print the results as JSON when everything has ended
    #[arg(long)]
    json: bool,
    /// Start the build on the server instead
    #[arg(long)]
    remote: bool,
    #[command(flatten)]
    server: Remote,
    #[command(flatten)]
    options: Options,
}

impl Build {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        if self.remote {
            return self.start();
        }

        let workspace = match self.options.valid()? {
            Ok(workspace) => workspace,
            Err(code) => return Ok(code),
        };
        let local = self.options.local()?;
        let plan = plan::create(&workspace, &self.targets, self.force, Timestamp::now())?;
        let publish = |dataset: &str, fingerprint: &str| local.publish(dataset, fingerprint);
        let report = |result: &StepResult| {
            if !self.json {
                show(result);
            }
        };
        let results = run::plan(&workspace, &plan, &self.approve, publish, report)?;

        if self.json {
            println!("{}", serde_json::to_string(&results).unwrap_or_default());
        }

        let failed = results
            .iter()
            .any(|result| matches!(result.status, Status::Failed | Status::Waiting));

        Ok(if failed { ExitCode::from(1) } else { ExitCode::SUCCESS })
    }
}

impl Build {
    fn start(&self) -> Result<ExitCode, Refusal> {
        let (environment, body) = self.options.build(&self.targets, self.force);
        let key = project_key(self.options.local()?.root())?;
        let run = self
            .server
            .post(&format!("projects/{key}/runs?env={}", encoded(environment)), &body)?;
        println!(
            "Run {} is {}",
            run["id"].as_str().unwrap_or_default(),
            run["status"].as_str().unwrap_or_default()
        );

        Ok(ExitCode::SUCCESS)
    }
}

/// One line per step, and one for each check that did not pass.
fn show(result: &StepResult) {
    let word = match result.status {
        Status::Built => "built",
        Status::Reused => "reuse",
        Status::Kept => "keep",
        Status::Inlined => "inline",
        Status::Waiting => "waits",
        Status::Failed => "FAIL",
        Status::Skipped => "skip",
    };
    // What was built says how much. Anything else says why nothing was built.
    let detail = match result.rows {
        _ if !result.error.is_empty() => result.error.clone(),
        Some(rows) => format!("rows={rows}"),
        None if result.status == Status::Built => String::new(),
        None => result.reason.clone(),
    };
    println!(
        "{}",
        format!("  {word:<6} {:<18} {:<12}  {detail}", result.node, result.fingerprint).trim_end()
    );

    for check in result
        .checks
        .iter()
        .filter(|check| check.status != datenstrecke_engine::checks::Status::Passed)
    {
        println!("         {}: {}: {}", check.node, check.label, check.detail);
    }
}
