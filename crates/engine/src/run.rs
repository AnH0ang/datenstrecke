//! Runs a finished plan: write the snapshots, check them, write what lives outside the store, move the pointers.

use std::collections::HashMap;
use std::sync::Arc;
use std::time::Instant;

use indexmap::IndexMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::Refusal;
use crate::checks::{CheckResult, Status as CheckStatus};
use crate::flow::Holds;
use crate::names::listed;
use crate::plan::{Action, Plan, Step};
use crate::store::Manifest;
use crate::transforms::{DATA, Outcome};
use crate::verify::checks_run;
use crate::workspace::Workspace;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Status {
    Built,
    Reused,
    Kept,
    Inlined,
    Waiting,
    Failed,
    Skipped,
}

impl Status {
    /// Whether what comes after it can run.
    pub const fn is_good(self) -> bool {
        matches!(self, Self::Built | Self::Reused | Self::Kept | Self::Inlined)
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct StepResult {
    pub node: String,
    pub status: Status,
    #[serde(default)]
    pub fingerprint: String,
    #[serde(default)]
    pub reason: String,
    #[serde(default)]
    pub rows: Option<u64>,
    #[serde(default)]
    pub duration: f64,
    #[serde(default)]
    pub peak_memory: Option<u64>,
    #[serde(default)]
    pub error: String,
    /// The results of every dataset of the step. Each names its dataset.
    #[serde(default)]
    pub checks: Vec<CheckResult>,
    /// The infrastructure failed, not the definition.
    #[serde(default)]
    pub retryable: bool,
}

impl StepResult {
    fn new(step: &Step, status: Status, reason: &str) -> Self {
        Self {
            node: step.node.clone(),
            status,
            fingerprint: step.fingerprint.clone(),
            reason: reason.to_owned(),
            rows: None,
            duration: 0.0,
            peak_memory: None,
            error: String::new(),
            checks: Vec::new(),
            retryable: false,
        }
    }

    /// What a step without work comes to.
    pub fn settled(step: &Step) -> Self {
        let status = match step.action {
            Action::Inline => Status::Inlined,
            Action::Keep => Status::Kept,
            Action::Reuse | Action::Build => Status::Reused,
        };

        Self::new(step, status, &step.reason)
    }

    pub fn skipped(step: &Step) -> Self {
        Self {
            fingerprint: String::new(),
            ..Self::new(step, Status::Skipped, "upstream failed")
        }
    }
}

/// What the caller of a step decides.
#[derive(Clone, Debug, Default)]
pub struct Order {
    /// What the project looked like, as a commit.
    pub commit: String,
    /// The datasets that a person has approved.
    pub approved: Vec<String>,
    pub forced: bool,
}

/// What a step leaves in each of its datasets.
fn compute(workspace: &Workspace, step: &Step, commit: &str) -> Result<IndexMap<String, Outcome>, Refusal> {
    let project = &workspace.project;
    let Some(transform) = project.transforms().get(&step.node) else {
        let frame = workspace.scan(&project.datasets()[&step.node])?;

        return Ok(IndexMap::from([(step.node.clone(), frame.into())]));
    };
    // What a model learns from: the input `data`, or else the first table.
    let mut tables = transform
        .inputs()
        .values()
        .filter(|dataset| project.holds(dataset) == Holds::Table);
    let learned = transform.inputs().get(DATA).or_else(|| tables.next());
    let input = learned.map(|dataset| {
        let fingerprint = workspace.planned.get(dataset).map_or("", String::as_str);
        format!("{dataset}@{fingerprint}")
    });
    let tags = [
        ("datenstrecke.input", input.unwrap_or_default()),
        ("datenstrecke.transform", step.node.clone()),
        ("datenstrecke.fingerprint", step.fingerprint.clone()),
        ("datenstrecke.commit", commit.to_owned()),
        ("datenstrecke.lock", project.lock_hash()),
        ("datenstrecke.environment", workspace.context.environment.clone()),
    ];
    let mut reads = workspace.reads(&step.node)?;
    reads.tags = tags
        .into_iter()
        .filter(|(_, value)| !value.is_empty())
        .map(|(name, value)| (name.to_owned(), value))
        .collect();

    Ok(transform
        .run(&reads)?
        .into_iter()
        .filter_map(|(port, outcome)| Some((transform.outputs().get(&port)?.clone(), outcome)))
        .collect())
}

/// Computes one step and writes a snapshot for each of its datasets. The manifests come last, so a crash leaves
/// nothing visible.
fn build(workspace: &Workspace, step: &Step, commit: &str) -> Result<IndexMap<String, Arc<Manifest>>, Refusal> {
    let (started, attempt) = (Instant::now(), Uuid::new_v4().simple().to_string());
    peak_memory_reset();
    let (project, store) = (&workspace.project, &workspace.store);
    let mut manifests = Vec::new();

    for (dataset, outcome) in compute(workspace, step, commit)? {
        if !step.stored.contains(&dataset) {
            continue;
        }

        let output = outcome
            .frame
            .map(|frame| store.write_rows(&dataset, &step.fingerprint, frame, &attempt[..8]))
            .transpose()?;

        if let Some(sample) = outcome.sample {
            store.put_sample(&dataset, &step.fingerprint, sample)?;
        }

        manifests.push(Manifest {
            // What a Python function returns is known for sure only now.
            kind: if outcome.model.is_some() {
                Holds::Model
            } else {
                project.holds(&dataset)
            },
            node: dataset,
            transform: if project.transforms().contains_key(&step.node) {
                step.node.clone()
            } else {
                String::new()
            },
            made_by: step.kind.clone(),
            fingerprint: step.fingerprint.clone(),
            parts: step.parts.clone(),
            created_at: Timestamp::now(),
            duration: 0.0,
            peak_memory: peak_memory(),
            commit: commit.to_owned(),
            run_date: workspace.context.run_date.clone(),
            output,
            model: outcome.model,
            metrics: outcome.metrics,
            report: outcome.report,
        });
    }

    let duration = started.elapsed().as_secs_f64();

    manifests
        .into_iter()
        .map(|manifest| Ok((manifest.node.clone(), store.put(Manifest { duration, ..manifest })?)))
        .collect()
}

/// Starts to count the memory of this process anew, so that a worker with many steps tells the peak of each.
/// Steps that run at the same time count together.
fn peak_memory_reset() {
    #[cfg(target_os = "linux")]
    if let Err(error) = std::fs::write("/proc/self/clear_refs", "5") {
        tracing::debug!("The peak of the memory cannot be reset: {error}");
    }
}

/// The most memory that this process has had since the last reset, in bytes.
fn peak_memory() -> Option<u64> {
    #[cfg(target_os = "linux")]
    {
        let status = std::fs::read_to_string("/proc/self/status").ok()?;
        let line = status.lines().find_map(|line| line.strip_prefix("VmHWM:"))?;

        line.trim()
            .trim_end_matches(" kB")
            .trim()
            .parse::<u64>()
            .ok()
            .map(|size| size * 1024)
    }

    #[cfg(not(target_os = "linux"))]
    None
}

/// One step: build or reuse its snapshots, check them, then write what lives outside the store. The caller moves the
/// pointers.
pub fn step(workspace: &Workspace, step: &Step, order: &Order) -> StepResult {
    let started = Instant::now();
    let mut result = StepResult::new(step, Status::Failed, &step.reason);

    if let Err(error) = attempt(workspace, step, order, &mut result) {
        tracing::warn!(step = step.node, "{error}");
        result.retryable = matches!(error.code, "storage" | "connection");
        result.error = error.message;
    }

    result.duration = started.elapsed().as_secs_f64();
    result
}

fn attempt(workspace: &Workspace, step: &Step, order: &Order, result: &mut StepResult) -> Result<(), Refusal> {
    let store = &workspace.store;
    let mut manifests = IndexMap::new();

    for output in &step.stored {
        if let Some(manifest) = store.manifest(output, &step.fingerprint)? {
            manifests.insert(output.clone(), manifest);
        }
    }

    let builds = step.action != Action::Reuse || manifests.len() < step.stored.len();

    if builds {
        manifests = build(workspace, step, &order.commit)?;
    }

    for (dataset, manifest) in &manifests {
        result
            .checks
            .extend(checks_run(workspace, manifest, order.approved.contains(dataset))?);
    }

    let blocked = result.checks.iter().filter(|check| check.blocks());
    let failed: Vec<_> = blocked
        .map(|check| format!("{} {}:{}", check.node, check.index, check.kind))
        .collect();
    let waiting = result.checks.iter().any(|check| check.status == CheckStatus::Waiting);

    // A dataset that is read from its connection keeps a snapshot at most. Its source is never written.
    if workspace.project.transforms().contains_key(&step.node) && failed.is_empty() && !waiting {
        for (dataset, manifest) in &manifests {
            let spec = &workspace.project.datasets()[dataset];

            // A pointer that is there says that the place was written.
            if spec.external() && (order.forced || workspace.current.get(dataset) != Some(&step.fingerprint)) {
                workspace.sink(store.scan(manifest)?, spec)?;
            }
        }
    }

    let counts: Vec<_> = manifests.values().filter_map(|manifest| manifest.rows()).collect();
    result.rows = (!counts.is_empty()).then(|| counts.iter().sum());
    result.peak_memory = manifests
        .values()
        .next()
        .filter(|_| builds)
        .and_then(|manifest| manifest.peak_memory);

    if failed.is_empty() {
        result.status = match (waiting, builds) {
            (true, _) => Status::Waiting,
            (false, true) => Status::Built,
            (false, false) => Status::Reused,
        };
    } else {
        result.error = format!("checks failed: {}; pointer not moved", listed(&failed));
    }

    Ok(())
}

/// The executor of one process: every step in the order of its dependencies. `publish` moves one pointer.
pub fn plan(
    workspace: &Workspace,
    plan: &Plan,
    approved: &[String],
    mut publish: impl FnMut(&str, &str) -> Result<(), Refusal>,
    mut report: impl FnMut(&StepResult),
) -> Result<Vec<StepResult>, Refusal> {
    let mut workspace = workspace.under(plan.fingerprints());
    let mut results: IndexMap<String, StepResult> = IndexMap::new();
    let mut good: HashMap<String, bool> = HashMap::new();

    if plan.models(&workspace.project).next().is_some() {
        workspace.python.expect_model();
    }

    for step in &plan.steps {
        let result = if !step
            .needs
            .iter()
            .all(|need| good.get(need).copied().unwrap_or_default())
        {
            StepResult::skipped(step)
        } else if step.settled {
            StepResult::settled(step)
        } else {
            let order = Order {
                commit: String::new(),
                approved: approved.to_vec(),
                forced: plan.forced(&step.node),
            };
            let result = self::step(&workspace, step, &order);

            if result.status.is_good() {
                for output in &step.stored {
                    publish(output, &step.fingerprint)?;
                    workspace.current.insert(output.clone(), step.fingerprint.clone());
                }
            }

            result
        };
        good.insert(step.node.clone(), result.status.is_good());
        report(&result);
        results.insert(step.node.clone(), result);
    }

    Ok(results.into_values().collect())
}
