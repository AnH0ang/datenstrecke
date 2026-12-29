use std::path::{Path, PathBuf};
use std::sync::Arc;

use datenstrecke_bridge::{Host, Options, Tracking};
use datenstrecke_engine::Refusal;
use datenstrecke_engine::local::LocalProject;
use datenstrecke_engine::python::{Absent, Python};

const PYTHON: &str = if cfg!(windows) { "python.exe" } else { "python" };

/// The interpreter of the environment that this program is installed in.
pub fn beside() -> Option<PathBuf> {
    let program = std::env::current_exe().ok()?;

    Some(program.with_file_name(PYTHON)).filter(|path| path.exists())
}

/// The interpreter of a project: the one that is asked for, the active one, or the one in the folder.
pub fn interpreter(root: &Path) -> Option<PathBuf> {
    let binary = |folder: PathBuf| folder.join(if cfg!(windows) { "Scripts" } else { "bin" }).join(PYTHON);
    let named = std::env::var_os("DATENSTRECKE_PYTHON").map(PathBuf::from);
    let active = std::env::var_os("VIRTUAL_ENV").map(|folder| binary(folder.into()));

    named
        .or(active)
        .into_iter()
        .chain([binary(root.join(".venv"))])
        .find(|path| path.exists())
}

/// Where the models of a project in a folder are kept.
pub fn tracking(local: &LocalProject) -> Result<Tracking, Refusal> {
    let folder = local.state().join("mlflow");
    std::fs::create_dir_all(&folder).map_err(|error| Refusal::new(format!("{}: {error}", folder.display())))?;

    Ok(Tracking {
        uri: format!("sqlite:///{}", folder.join("mlflow.db").display()),
        workspace: None,
        artifacts: Some(format!("file://{}", folder.join("mlartifacts").display())),
    })
}

/// Runs the code of the project, or refuses to when there is no Python for it.
pub fn host(local: &LocalProject) -> Result<Arc<dyn Python>, Refusal> {
    let Some(python) = interpreter(local.root()) else {
        return Ok(Arc::new(Absent));
    };
    let host = Host::start(Options {
        command: vec![
            python.to_string_lossy().into_owned(),
            "-m".into(),
            "datenstrecke.worker".into(),
        ],
        folder: local.root().to_path_buf(),
        // It is the machine of whoever starts this, and their own code.
        environment: std::env::vars().collect(),
        tracking: tracking(local)?,
        spares: 1,
    })?;

    Ok(Arc::new(host.logging(|line| eprintln!("         {line}"))))
}
