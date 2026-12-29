//! The first rows of a dataset, of what a transform would write, or of what breaks a check.

use std::sync::Arc;

use jiff::Timestamp;
use polars::prelude::*;
use serde::{Deserialize, Serialize};

use crate::flow::Holds;
use crate::ops::Op;
use crate::sample::{Kind, Sample};
use crate::transforms::{Frames, Task};
use crate::workspace::Workspace;
use crate::{Refusal, plan};

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct PreviewRequest {
    /// A dataset, for its rows, or a transform, for what it would write.
    pub node: String,
    /// For a transform: the output port. Empty is the first one.
    pub output: String,
    /// For a query transform: how many ops to apply. `None` applies all.
    pub ops: Option<usize>,
    pub rows: u32,
    /// How many rows to read of each input.
    pub limit: u32,
    pub sample: Sample,
    /// A column whose most frequent values are wanted in the place of the rows.
    pub column: String,
    /// The index of a check whose failing rows are wanted.
    pub violations: Option<usize>,
}

impl Default for PreviewRequest {
    fn default() -> Self {
        Self {
            node: String::new(),
            output: String::new(),
            ops: None,
            rows: 1_000,
            limit: 100_000,
            sample: Sample::default(),
            column: String::new(),
            violations: None,
        }
    }
}

/// What is known about the rows of a preview.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct PreviewAnswer {
    pub rows: usize,
    pub limit: u32,
    /// Whether they were computed from the first rows of the inputs.
    pub sampled: bool,
    pub total: Option<u64>,
    pub outputs: Vec<String>,
    pub output: String,
}

pub fn read(workspace: &Workspace, request: &PreviewRequest) -> Result<(DataFrame, PreviewAnswer), Refusal> {
    let (mut frame, answer) = planned(workspace, request)?;

    if !request.column.is_empty() {
        let order = SortMultipleOptions::default().with_order_descending_multi([true, false]);
        frame = frame
            .group_by([col(request.column.as_str()).alias("value")])
            .agg([len().alias("count")])
            .sort(["count", "value"], order);
    }

    let last = request.sample.kind == Kind::Last && request.column.is_empty();
    let frame = if last {
        frame.tail(request.rows)
    } else {
        frame.limit(request.rows)
    };
    let found = frame.collect()?;
    let rows = found.height();

    Ok((found, PreviewAnswer { rows, ..answer }))
}

/// The rows that were asked for, before they are read.
pub fn planned(workspace: &Workspace, request: &PreviewRequest) -> Result<(LazyFrame, PreviewAnswer), Refusal> {
    let mut workspace = workspace.clone();
    let begun = workspace
        .project
        .begun()
        .get(&request.node)
        .and_then(|transform| match &transform.task {
            Task::Query(query) => Some(query.ops.len()),
            _ => None,
        });

    if begun.zip(request.ops).is_some_and(|(there, wanted)| wanted <= there) {
        workspace.project = Arc::new(workspace.project.resumed(&request.node));
    }

    if !workspace.project.is_node(&request.node) {
        let own = workspace
            .project
            .diagnostics
            .iter()
            .find(|item| item.node.as_ref() == Some(&request.node));
        let message = own.map_or_else(
            || format!("No dataset or transform {}", request.node),
            |item| item.message.clone(),
        );

        return Err(Refusal::new(message).with_code("unknown_node"));
    }

    let targets = std::slice::from_ref(&request.node);
    let planned = plan::create(&workspace, targets, false, Timestamp::now())?.fingerprints();
    let workspace = Workspace {
        // The first rows are cut where they are read. Any other sample is taken from all of them.
        limit: (request.sample.kind == Kind::First).then_some(request.limit),
        preview: true,
        ..workspace.under(planned)
    };

    if let Some(index) = request.violations {
        violations(&workspace, request, index)
    } else if workspace.project.transforms().contains_key(&request.node) {
        transform(&workspace, request)
    } else {
        dataset(&workspace, request)
    }
}

/// What a transform would write to one of its outputs.
fn transform(workspace: &Workspace, request: &PreviewRequest) -> Result<(LazyFrame, PreviewAnswer), Refusal> {
    let mut transform = workspace.project.transforms()[&request.node].clone();

    if !transform.is_plan() {
        return Err(Refusal::new(format!(
            "A {} transform shows no rows. Open what it writes",
            transform.tag()
        )));
    }

    if let (Task::Query(query), Some(wanted)) = (&mut transform.task, request.ops) {
        query.ops.truncate(wanted);
        // An output that a later op writes is not there yet.
        let written: Vec<_> = query.ops.iter().flat_map(Op::writes).map(str::to_owned).collect();
        transform
            .wiring
            .outputs
            .retain(|port, _| port == "data" || written.contains(port));
    }

    let mut reads = workspace.reads(&request.node)?;
    reads.frames = request.sample.take(reads.frames, request.limit, reads.context)?;
    let mut frames = transform.compile(&reads)?;
    let outputs: Vec<_> = frames.keys().cloned().collect();
    let output = outputs
        .iter()
        .find(|port| **port == request.output)
        .or_else(|| outputs.first())
        .cloned()
        .ok_or_else(|| Refusal::new("The transform writes nothing"))?;
    let frame = frames
        .shift_remove(&output)
        .ok_or_else(|| Refusal::new("The transform writes nothing"))?;

    Ok((
        frame,
        PreviewAnswer {
            limit: request.limit,
            sampled: true,
            outputs,
            output,
            ..PreviewAnswer::default()
        },
    ))
}

/// The rows of a snapshot, or what the dataset would hold as long as there is none.
fn dataset(workspace: &Workspace, request: &PreviewRequest) -> Result<(LazyFrame, PreviewAnswer), Refusal> {
    let (name, project) = (&request.node, &workspace.project);

    if project.holds(name) == Holds::Model {
        return Err(Refusal::new(format!("{name} is a model and has no rows to show")));
    }

    let manifest = if project.stored(name) {
        workspace.snapshot_planned(name)?
    } else {
        None
    };
    let frames = Frames::from([(name.clone(), workspace.frame(name)?)]);
    let mut frames = request.sample.take(frames, request.limit, &workspace.context)?;
    let frame = frames.shift_remove(name).unwrap_or_else(|| DataFrame::empty().lazy());
    let answer = PreviewAnswer {
        limit: request.limit,
        sampled: manifest.is_none(),
        total: manifest.and_then(|manifest| manifest.rows()),
        ..PreviewAnswer::default()
    };

    Ok((frame, answer))
}

/// The rows of the newest snapshot that break a check, also when its pointer never moved.
fn violations(
    workspace: &Workspace,
    request: &PreviewRequest,
    index: usize,
) -> Result<(LazyFrame, PreviewAnswer), Refusal> {
    let manifest = workspace
        .snapshot_planned(&request.node)?
        .filter(|manifest| manifest.output.is_some())
        .ok_or_else(|| Refusal::new(format!("{} has no snapshot with this definition", request.node)))?;
    let checks = workspace
        .project
        .datasets()
        .get(&request.node)
        .map(|dataset| dataset.checks.as_slice());
    let check = checks
        .and_then(|checks| checks.get(index))
        .ok_or_else(|| Refusal::new("There is no such check"))?;
    let rows = check
        .violations(workspace.store.scan(&manifest)?, &workspace.context)?
        .ok_or_else(|| {
            Refusal::new(format!(
                "A {} check looks at the whole snapshot, not at single rows",
                check.tag()
            ))
        })?;

    Ok((
        rows,
        PreviewAnswer {
            limit: request.rows,
            ..PreviewAnswer::default()
        },
    ))
}
