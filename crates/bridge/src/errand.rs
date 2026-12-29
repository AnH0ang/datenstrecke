use std::path::PathBuf;
use std::sync::Mutex;

use datenstrecke_engine::Refusal;
use datenstrecke_engine::python::{Answer, Errand};
use polars::prelude::*;
use serde::Deserialize;
use serde_json::{Value, json};
use tempfile::TempDir;
use tokio::sync::oneshot;

/// An errand on its way: what Python is told, and the folder through which the rows go.
pub struct Job {
    pub id: String,
    pub told: Value,
    folder: TempDir,
    reply: Mutex<Option<oneshot::Sender<Reply>>>,
}

/// What Python answers.
#[derive(Debug, Deserialize)]
#[serde(untagged)]
pub enum Reply {
    Done {
        value: Value,
        /// The tables that it sent before, in their order.
        #[serde(default)]
        tables: Vec<String>,
        /// Modules that take long to import, and that it needed.
        #[serde(default)]
        used: Vec<String>,
        /// Whether the process waits for the next errand. It ends after a step that has left something behind, and when
        /// it has used a lot of memory.
        #[serde(default)]
        stays: bool,
    },
    Failed {
        error: String,
        #[serde(default)]
        field: String,
        /// The infrastructure failed, not the definition.
        #[serde(default)]
        retryable: bool,
        #[serde(default)]
        stays: bool,
    },
}

fn failed(error: impl std::fmt::Display) -> Refusal {
    Refusal::new(error.to_string()).with_code("storage")
}

/// Only what the engine itself calls a port gets into a path.
fn is_name(name: &str) -> bool {
    !name.is_empty() && name.chars().all(|part| part.is_ascii_alphanumeric() || part == '_')
}

impl Reply {
    pub const fn stays(&self) -> bool {
        match self {
            Self::Done { stays, .. } | Self::Failed { stays, .. } => *stays,
        }
    }
}

impl Job {
    /// Writes the rows down for Python to fetch, and describes what is to be done.
    pub fn new(errand: Errand<'_>, more: &Value) -> Result<(Self, oneshot::Receiver<Reply>), Refusal> {
        let folder = tempfile::Builder::new()
            .prefix("datenstrecke-")
            .tempdir()
            .map_err(failed)?;
        let (inputs, outputs) = (folder.path().join("inputs"), folder.path().join("outputs"));
        std::fs::create_dir(&inputs).map_err(failed)?;
        std::fs::create_dir(&outputs).map_err(failed)?;
        let mut tables = Vec::new();

        for (port, frame) in errand.tables {
            write(frame, &inputs.join(format!("{port}.arrow")))?;
            tables.push(port);
        }

        let mut models = serde_json::Map::new();

        for (port, model) in errand.models {
            let sampled = model.sample.is_some();

            if let Some(sample) = model.sample {
                write(sample.lazy(), &inputs.join(format!("{port}__sample.arrow")))?;
            }

            models.insert(
                port,
                json!({ "manifest": model.manifest, "metrics": model.metrics, "sampled": sampled }),
            );
        }

        let context = errand.context;
        let params: serde_json::Map<_, _> = context
            .params
            .iter()
            .map(|(name, value)| (name.clone(), json!(value)))
            .collect();
        let id = uuid::Uuid::new_v4().simple().to_string();
        let told = json!({
            "id": id,
            "kind": errand.kind,
            "settings": errand.settings,
            "context": { "run_date": context.run_date, "environment": context.environment, "params": params },
            "tables": tables,
            "models": models,
            "tags": errand.tags,
            "place": more,
        });
        let (sender, receiver) = oneshot::channel();

        Ok((
            Self {
                id,
                told,
                folder,
                reply: Mutex::new(Some(sender)),
            },
            receiver,
        ))
    }

    pub fn input(&self, name: &str) -> Option<PathBuf> {
        is_name(name).then(|| self.folder.path().join("inputs").join(format!("{name}.arrow")))
    }

    pub fn output(&self, name: &str) -> Option<PathBuf> {
        is_name(name).then(|| self.folder.path().join("outputs").join(format!("{name}.arrow")))
    }

    /// Hands over the answer. Only the first one counts.
    pub fn answer(&self, reply: Reply) -> bool {
        let sender = self.reply.lock().ok().and_then(|mut sender| sender.take());

        sender.is_some_and(|sender| sender.send(reply).is_ok())
    }

    /// The answer as the engine wants it.
    pub fn finish(&self, reply: Reply) -> Result<Answer, Refusal> {
        match reply {
            Reply::Failed {
                error,
                field,
                retryable,
                ..
            } => Err(Refusal::new(error)
                .at(field)
                .with_code(if retryable { "storage" } else { "python" })),
            Reply::Done { value, tables, .. } => {
                let tables = tables.into_iter().map(|name| {
                    let path = self
                        .output(&name)
                        .ok_or_else(|| Refusal::new(format!("{name} is no valid name")))?;
                    let file = std::fs::File::open(&path).map_err(failed)?;
                    // Read as a whole. Mapped into the memory, it could still be changed by the process.
                    let rows = IpcReader::new(file).finish()?;

                    Ok((name, rows.lazy()))
                });

                Ok(Answer {
                    value,
                    tables: tables.collect::<Result<_, Refusal>>()?,
                })
            }
        }
    }
}

fn write(frame: LazyFrame, path: &std::path::Path) -> Result<(), Refusal> {
    let target = SinkDestination::File {
        target: SinkTarget::Path(PlRefPath::new(path.to_string_lossy())),
    };
    let format = FileWriteFormat::Ipc(IpcWriterOptions::default());
    frame
        .sink(target, format, UnifiedSinkArgs::default())?
        .collect_with_engine(Engine::Streaming)?;

    Ok(())
}
