use std::path::PathBuf;
use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::flow::MANIFEST;
use datenstrecke_engine::local::LocalProject;

/// Upgrade files to the current format version.
#[derive(Args)]
pub struct Migrate {
    /// The project folder
    #[arg(long, short = 'C', default_value = ".")]
    project: PathBuf,
}

impl Migrate {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let project = LocalProject::open(&self.project, "dev")?.load()?;
        let Some(manifest) = &project.manifest else {
            let wrong = project.diagnostics.iter().find(|found| found.file == MANIFEST);
            let message = wrong.map_or_else(|| format!("{MANIFEST} is not valid"), |found| found.message.clone());

            return Err(Refusal::new(message));
        };
        println!("Format version {} is current. Nothing to migrate", manifest.version);

        Ok(ExitCode::SUCCESS)
    }
}
