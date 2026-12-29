use std::collections::BTreeSet;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use datenstrecke_engine::Refusal;
use datenstrecke_engine::python::{Answer, Errand, Kind, Python};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tokio::net::TcpListener;
use tokio::runtime::{Builder, Handle, Runtime};

use crate::api::{Shared, router};
use crate::errand::{Job, Reply};
use crate::worker::{Log, State, Worker};

/// Where models are kept.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Tracking {
    pub uri: String,
    pub workspace: Option<String>,
    /// Where the files of models go, for a server of `MLflow` that does not say so itself.
    pub artifacts: Option<String>,
}

/// How Python is started for a project.
#[derive(Clone, Debug, Default)]
pub struct Options {
    /// The interpreter of the project, with what it runs.
    pub command: Vec<String>,
    /// The files of the project. Its modules are imported from here.
    pub folder: PathBuf,
    /// All that the process finds in its environment.
    pub environment: Vec<(String, String)>,
    pub tracking: Tracking,
    /// How many processes wait with their imports done.
    pub spares: usize,
}

struct Pool {
    options: Options,
    address: String,
    shared: Arc<Shared>,
    waiting: Mutex<Vec<Worker>>,
    /// Processes that have done something already, and wait for more of it.
    regulars: Mutex<Vec<Worker>>,
    /// What the last errands needed, so that the next processes import it before they are needed.
    warm: Mutex<BTreeSet<String>>,
    /// Goes last, after everything that runs on it.
    runtime: Mutex<Option<Runtime>>,
    handle: Handle,
}

/// Runs what needs Python in processes of the project. Copies share their processes.
#[derive(Clone)]
pub struct Host {
    pool: Arc<Pool>,
    log: Option<Log>,
    cancelled: Arc<AtomicBool>,
}

fn failed(error: impl std::fmt::Display) -> Refusal {
    Refusal::new(format!("The connection to Python could not be set up: {error}")).with_code("storage")
}

impl Host {
    pub fn start(options: Options) -> Result<Self, Refusal> {
        let runtime = Builder::new_multi_thread()
            .worker_threads(2)
            .thread_name("python-bridge")
            .enable_all()
            .build()
            .map_err(failed)?;
        let shared = Arc::new(Shared::default());
        // Nobody but this machine can reach it, and nobody without a token gets an answer.
        let listener = runtime.block_on(TcpListener::bind(("127.0.0.1", 0))).map_err(failed)?;
        let address = format!("http://{}", listener.local_addr().map_err(failed)?);
        let routes = router(Arc::clone(&shared));
        runtime.spawn(async move {
            if let Err(error) = axum::serve(listener, routes).await {
                tracing::error!("The connection to Python ended: {error}");
            }
        });
        let pool = Pool {
            options,
            address,
            shared,
            waiting: Mutex::default(),
            regulars: Mutex::default(),
            warm: Mutex::default(),
            handle: runtime.handle().clone(),
            runtime: Mutex::new(Some(runtime)),
        };

        Ok(Self {
            pool: Arc::new(pool),
            log: None,
            cancelled: Arc::default(),
        })
    }

    /// The same processes, with their lines going to `log`.
    #[must_use]
    pub fn logging(&self, log: impl Fn(&str) + Send + Sync + 'static) -> Self {
        Self {
            log: Some(Arc::new(log)),
            ..self.clone()
        }
    }

    /// The same processes, for work that `cancelled` ends.
    #[must_use]
    pub fn cancelled_by(&self, cancelled: Arc<AtomicBool>) -> Self {
        Self {
            cancelled,
            ..self.clone()
        }
    }

    /// Starts the processes that wait, so that the first step does not have to.
    pub fn warm(&self) {
        let pool = Arc::clone(&self.pool);

        self.pool.handle.spawn(async move { pool.fill() });
    }
}

impl Pool {
    fn start(&self) -> Result<Worker, Refusal> {
        let warm = self
            .warm
            .lock()
            .map(|warm| warm.iter().cloned().collect::<Vec<_>>().join(","))
            .unwrap_or_default();

        Worker::start(&self.options, &self.address, &warm, &self.shared)
    }

    fn fill(&self) {
        let Ok(mut waiting) = self.waiting.lock() else { return };
        waiting.retain_mut(Worker::is_alive);

        while waiting.len() < self.options.spares {
            match self.start() {
                Ok(worker) => waiting.push(worker),
                Err(error) => {
                    // The step that needs it tells its reader.
                    tracing::debug!("{error}");
                    return;
                }
            }
        }
    }

    /// Starts a process with everything that a model needs, unless one is there that has it already.
    fn expect_model(&self) {
        let Ok(mut regulars) = self.regulars.lock() else { return };
        regulars.retain_mut(Worker::is_alive);

        if regulars.is_empty()
            && let Ok(mut worker) = Worker::start(&self.options, &self.address, "models", &self.shared)
        {
            worker.state = State::Preparing;
            regulars.push(worker);
        }
    }

    /// A process for one errand: one that has done others before, if there is one.
    fn worker(&self, kind: Kind) -> Result<Worker, Refusal> {
        let wanted: &[State] = if kind.is_about_models() {
            &[State::Loaded, State::Preparing, State::Light]
        } else {
            // One that has everything already is the best for a step, too. It may import the same.
            &[State::Loaded, State::Light]
        };

        if let Ok(mut regulars) = self.regulars.lock() {
            regulars.retain_mut(Worker::is_alive);
            let place = |state| regulars.iter().position(|worker| worker.state == state);

            if let Some(place) = wanted.iter().copied().find_map(place) {
                return Ok(regulars.remove(place));
            }
        }

        let spare = self.waiting.lock().ok().and_then(|mut waiting| {
            waiting.retain_mut(Worker::is_alive);
            // The one that has waited the longest has its imports done.
            (!waiting.is_empty()).then(|| waiting.remove(0))
        });

        spare.map_or_else(|| self.start(), Ok)
    }
}

impl Pool {
    /// Keeps a process for the next errand. A few are enough, because each has scikit-learn in its memory.
    fn keep(&self, worker: Worker) {
        const KEPT: usize = 2;
        worker.forget();

        if let Ok(mut regulars) = self.regulars.lock()
            && regulars.len() < KEPT
        {
            regulars.push(worker);
        }
    }
}

impl Drop for Pool {
    fn drop(&mut self) {
        if let Ok(regulars) = self.regulars.get_mut() {
            regulars.clear();
        }

        if let Ok(waiting) = self.waiting.get_mut() {
            waiting.clear();
        }

        if let Some(runtime) = self.runtime.get_mut().ok().and_then(Option::take) {
            // Dropping a runtime waits for it, which is not allowed on a thread of another one.
            runtime.shutdown_background();
        }
    }
}

impl Python for Host {
    fn expect_model(&self) {
        let pool = Arc::clone(&self.pool);

        self.pool.handle.spawn(async move { pool.expect_model() });
    }

    /// Waits for the answer, so it belongs on a thread that may wait.
    fn run(&self, errand: Errand<'_>) -> Result<Answer, Refusal> {
        const GLANCE: Duration = Duration::from_millis(200);
        let place: Value = json!({ "folder": self.pool.options.folder, "tracking": self.pool.options.tracking });
        let kind = errand.kind;
        let (job, mut reply) = Job::new(errand, &place)?;
        let job = Arc::new(job);

        self.pool
            .handle
            .block_on(async {
                let mut worker = self.pool.worker(kind)?;
                worker.assign(Arc::clone(&job), self.log.clone());
                let answer = loop {
                    tokio::select! {
                        found = &mut reply => break found.map_err(|_| Refusal::new("The answer of Python was lost")),
                        error = worker.ended() => {
                            // It may have answered just before it ended.
                            break reply.try_recv().map_err(|_| error);
                        }
                        () = tokio::time::sleep(GLANCE) => {
                            if self.cancelled.load(Ordering::Relaxed) {
                                worker.kill().await;
                                break Err(Refusal::new("The run was cancelled").with_code("cancelled"));
                            }
                        }
                    }
                };

                if let Ok(Reply::Done { used, stays, .. }) = &answer {
                    worker.state = if used.is_empty() { State::Light } else { State::Loaded };

                    // A process that stays has them already. The next new one is for whatever ends its process.
                    if !stays && let Ok(mut warm) = self.pool.warm.lock() {
                        *warm = used.iter().cloned().collect();
                    }
                }

                // The next step finds a process that is ready, if it comes later than its imports take.
                self.warm();

                if answer.is_ok() {
                    worker.silence().await;
                }

                if answer.as_ref().is_ok_and(Reply::stays) {
                    self.pool.keep(worker);
                } else if answer.is_ok() {
                    // The answer is there. What the process still tidies up is nobody's concern.
                    tokio::spawn(async move { worker.stop().await });
                }

                answer
            })
            .and_then(|reply| job.finish(reply))
    }
}
