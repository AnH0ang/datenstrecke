use std::path::PathBuf;
use std::process::{Command, ExitCode};

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::templates::{self, TEMPLATES};

/// Create a project from a template.
#[derive(Args)]
pub struct Init {
    /// The folder, which also names the project
    name: PathBuf,
    /// `empty`, `churn` or `bikeshare`
    #[arg(long, default_value = "empty")]
    template: String,
}

impl Init {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let folder = self.name;
        let failed = |error: std::io::Error| Refusal::new(format!("{}: {error}", folder.display()));
        let template = templates::find(&self.template).ok_or_else(|| {
            let known: Vec<_> = TEMPLATES.iter().map(|template| template.name()).collect();
            Refusal::new(format!("No template {}. There are {}", self.template, known.join(", ")))
        })?;

        if folder.exists() && std::fs::read_dir(&folder).map_err(failed)?.next().is_some() {
            return Err(Refusal::new(format!("{} is not empty", folder.display())));
        }

        let name = folder.file_name().unwrap_or_default().to_string_lossy();

        for (path, text) in template.files(&name, None) {
            let file = folder.join(path);
            std::fs::create_dir_all(file.parent().unwrap_or(&folder)).map_err(failed)?;
            std::fs::write(file, text).map_err(failed)?;
        }

        // The connection `project` is the folder `data` itself on a laptop.
        template.seed(&folder.join("data"), &folder.join("data"))?;

        // Only uv can finish the lockfile: it holds the hashes that PyPI has of the installed version.
        let uv = std::env::var_os("UV").unwrap_or_else(|| "uv".into());
        let locked = Command::new(uv).args(["lock", "--quiet"]).current_dir(&folder).status();

        if !locked.is_ok_and(|status| status.success()) {
            let lock = folder.join("uv.lock");
            eprintln!(
                "warn   {} is not up to date. Run uv lock in the project",
                lock.display()
            );
        }

        println!(
            "Created {0}. Next: cd {0} && uv run datenstrecke build",
            folder.display()
        );

        Ok(ExitCode::SUCCESS)
    }
}
