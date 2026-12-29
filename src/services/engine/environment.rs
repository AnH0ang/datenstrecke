use std::path::{Path, PathBuf};
use std::process::Command;

use datenstrecke_engine::hashing::digest;

use crate::config::{EngineConfig, Paths};
use crate::support::Problem;

/// The interpreter of the Python environment that a project locks. Projects with the same lockfile share one.
pub fn ensure(checkout: &Path) -> laravel::Result<PathBuf> {
    let config = laravel::config();

    if let Some(python) = &config.section::<EngineConfig>().python {
        return Ok(python.clone());
    }

    let lock = std::fs::read_to_string(checkout.join("uv.lock"))
        .map_err(|_| Problem::new("no_lock", "The project has no uv.lock. Lock its dependencies first"))?;
    let environments = std::path::absolute(&config.section::<Paths>().environments)?;
    let name = digest(&lock, 8);
    let folder = environments.join(&name);
    let (python, ready) = (folder.join("bin/python"), folder.join(".ready"));

    if ready.exists() {
        return Ok(python);
    }

    std::fs::create_dir_all(&environments)?;
    // One process installs, and the others wait for it.
    let guard = std::fs::File::create(environments.join(format!("{name}.lock")))?;
    guard.lock()?;

    if !ready.exists() {
        // The package comes with the server, and everything that it needs from the lockfile.
        let installed = Command::new("uv")
            .args(["sync", "--frozen", "--no-dev", "--no-install-package", "datenstrecke"])
            .current_dir(checkout)
            .env("UV_PROJECT_ENVIRONMENT", &folder)
            .env_remove("VIRTUAL_ENV")
            .output()?;

        if !installed.status.success() {
            let output = String::from_utf8_lossy(&installed.stderr).trim().to_owned();
            let last = output.lines().last().unwrap_or("uv gave no reason").to_owned();

            return Err(Problem::new(
                "environment",
                format!("The Python environment cannot be installed: {last}"),
            )
            .into());
        }

        std::fs::write(&ready, "")?;
    }

    Ok(python)
}
