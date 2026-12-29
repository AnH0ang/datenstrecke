use std::path::PathBuf;
use std::sync::{Arc, LazyLock};
use std::time::Duration;

use datenstrecke_bridge::{Host, Options, Tracking};
use datenstrecke_engine::Refusal;
use datenstrecke_engine::python::{Answer, Errand, Python};
use moka::sync::Cache;

use super::environment;
use crate::config::{EngineConfig, Mlflow, Paths};
use crate::services::git::Repository;
use crate::support::Problem;

/// The processes of each checkout. One that nobody asks for a while goes, and its waiting processes with it.
static HOSTS: LazyLock<Cache<PathBuf, Host>> = LazyLock::new(|| {
    Cache::builder()
        .max_capacity(20)
        .time_to_idle(Duration::from_secs(600))
        .build()
});

/// Runs the code of a project at one commit. Neither the checkout nor the environment is made before it is needed,
/// because most questions never get to Python.
#[derive(Clone)]
pub struct Interpreter {
    pub slug: String,
    pub commit: String,
    /// What a run adds to the processes: where their lines go, and what stops them.
    adjust: Option<Arc<dyn Fn(Host) -> Host + Send + Sync>>,
}

impl Interpreter {
    pub fn new(slug: &str, commit: &str) -> Self {
        Self {
            slug: slug.to_owned(),
            commit: commit.to_owned(),
            adjust: None,
        }
    }

    #[must_use]
    pub fn adjusted(self, adjust: impl Fn(Host) -> Host + Send + Sync + 'static) -> Self {
        Self {
            adjust: Some(Arc::new(adjust)),
            ..self
        }
    }

    pub fn host(&self) -> laravel::Result<Host> {
        let checkout = std::path::absolute(Repository::open(&self.slug)?.checkout(&self.commit)?)?;

        if let Some(host) = HOSTS.get(&checkout) {
            return Ok(host);
        }

        let python = environment::ensure(&checkout)?;
        let config = laravel::config();
        let host = Host::start(Options {
            command: vec![
                python.to_string_lossy().into_owned(),
                "-m".into(),
                "datenstrecke.worker".into(),
            ],
            folder: checkout.clone(),
            environment: surroundings()?,
            tracking: Tracking {
                uri: config.section::<Mlflow>().tracking_uri.clone(),
                workspace: Some(self.slug.clone()),
                artifacts: None,
            },
            spares: config.section::<EngineConfig>().spares,
        })
        .map_err(Problem::from)?;
        HOSTS.insert(checkout, host.clone());

        Ok(host)
    }
}

impl Python for Interpreter {
    fn expect_model(&self) {
        // Without an environment there is nothing to prepare, and the step itself says why.
        if let Ok(host) = self.host() {
            host.expect_model();
        }
    }

    fn run(&self, errand: Errand<'_>) -> Result<Answer, Refusal> {
        let host = self.host().map_err(|error| match error.downcast_ref::<Problem>() {
            Some(problem) => Refusal::new(problem.reason().message.clone()).with_code("python"),
            None => Refusal::new(error.to_string()).with_code("storage"),
        })?;

        match &self.adjust {
            Some(adjust) => adjust(host).run(errand),
            None => host.run(errand),
        }
    }
}

/// What the code of a project sees. Nothing of the server's own environment is passed on.
pub fn surroundings() -> laravel::Result<Vec<(String, String)>> {
    let config = laravel::config();
    let paths = config.section::<Paths>();
    let environments = std::path::absolute(&paths.environments)?;
    let below = |name: &str| environments.join(name).to_string_lossy().into_owned();
    std::fs::create_dir_all(environments.join("home"))?;

    Ok([
        (
            "PATH",
            std::env::var("PATH").unwrap_or_else(|_| "/usr/bin:/bin".to_owned()),
        ),
        ("HOME", below("home")),
        ("LANG", "C.UTF-8".to_owned()),
        // Nobody but the people of an installation learns what it does.
        ("MLFLOW_DISABLE_TELEMETRY", "true".to_owned()),
        // The package comes with the server. A lockfile only says what it needs.
        (
            "PYTHONPATH",
            std::path::absolute(&paths.package)?.to_string_lossy().into_owned(),
        ),
        // Without this every process compiles scikit-learn again, which takes seconds.
        ("PYTHONPYCACHEPREFIX", below("bytecode")),
        ("MPLBACKEND", "agg".to_owned()),
        // MLflow draws plots of an evaluation. Without this it looks for the fonts of the system each time, for half
        // a minute.
        ("MPLCONFIGDIR", below("matplotlib")),
        // A wrong address should fail in seconds, and not after the minutes that MLflow waits by default.
        ("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "3".to_owned()),
    ]
    .map(|(name, value)| (name.to_owned(), value))
    .to_vec())
}
