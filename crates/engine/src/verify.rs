//! Runs the checks of a dataset against a snapshot, all in one aggregation.

use std::collections::HashMap;
use std::sync::Arc;

use indexmap::IndexMap;
use polars::prelude::*;

use crate::checks::{Check, CheckResult, Found, Severity, Status, Subject, Verdict};
use crate::expression::Context;
use crate::store::Manifest;
use crate::workspace::Workspace;
use crate::{Refusal, sql};

/// The checks of a dataset by the key of their result, which changes with the snapshot they compare with.
fn keyed<'a>(workspace: &'a Workspace, dataset: &str) -> Result<IndexMap<String, (usize, &'a Check)>, Refusal> {
    let checks = workspace
        .project
        .datasets()
        .get(dataset)
        .map(|dataset| dataset.checks.as_slice())
        .unwrap_or_default();

    checks
        .iter()
        .enumerate()
        .map(|(index, check)| {
            // `previous` has no fingerprint in the pointers: such a check is judged once, when the snapshot is new.
            let reference = check
                .reference()
                .and_then(|name| workspace.current.get(name))
                .map_or("", String::as_str);

            Ok((check.key(&workspace.context, reference)?, (index, check)))
        })
        .collect()
}

/// How many checks still stand between a snapshot and its pointer.
pub fn checks_open(workspace: &Workspace, manifest: &Manifest) -> Result<usize, Refusal> {
    let checks = keyed(workspace, &manifest.node)?;

    if checks.is_empty() {
        return Ok(0);
    }

    let known = workspace.store.checks(&manifest.node, &manifest.fingerprint)?;
    let open = checks
        .iter()
        .filter(|(key, (_, check))| match known.get(*key).map(|result| result.status) {
            None | Some(Status::Waiting) => true,
            Some(Status::Failed) => check.severity == Severity::Error,
            Some(Status::Passed) => false,
        });

    Ok(open.count())
}

/// Results for every check of the dataset. Known results are kept, new checks run on the full snapshot.
pub fn checks_run(workspace: &Workspace, manifest: &Manifest, approved: bool) -> Result<Vec<CheckResult>, Refusal> {
    let (dataset, store) = (manifest.node.as_str(), &workspace.store);
    let checks = keyed(workspace, dataset)?;

    if checks.is_empty() {
        return Ok(Vec::new());
    }

    let mut known = store.checks(dataset, &manifest.fingerprint)?;
    known.retain(|_, result| result.status != Status::Waiting);
    let fresh: IndexMap<&str, &Check> = checks
        .iter()
        .filter(|(key, _)| !known.contains_key(*key))
        .map(|(key, (_, check))| (key.as_str(), *check))
        .collect();
    let frame = if manifest.output.is_some() {
        store.scan(manifest)?
    } else {
        DataFrame::empty().lazy()
    };
    let values = aggregate(frame.clone(), &fresh, &workspace.context)?;
    let current = workspace
        .snapshot(dataset)?
        .filter(|current| current.fingerprint != manifest.fingerprint);
    let subject = Subject {
        frame,
        context: &workspace.context,
        metrics: &manifest.metrics,
        current_metrics: &current.map(|current| current.metrics.clone()).unwrap_or_default(),
        references: &references(workspace, dataset, &fresh)?,
        approved,
    };
    let mut results = Vec::with_capacity(checks.len());

    for (key, (index, check)) in &checks {
        let verdict = match known.get(key) {
            Some(result) => Verdict {
                status: result.status,
                detail: result.detail.clone(),
                value: result.value,
            },
            None => check.verdict(values.get(key.as_str()).unwrap_or(&Found::new()), &subject)?,
        };
        results.push(CheckResult {
            node: dataset.to_owned(),
            key: key.clone(),
            index: *index,
            kind: check.tag().to_owned(),
            label: check.label(),
            severity: check.severity,
            status: verdict.status,
            detail: verdict.detail,
            value: verdict.value,
        });
    }

    store.put_checks(dataset, &manifest.fingerprint, &results)?;

    Ok(results)
}

/// The data that drift checks compare with: the rows a model learned from, a table, or the snapshot before.
fn references(
    workspace: &Workspace,
    dataset: &str,
    checks: &IndexMap<&str, &Check>,
) -> Result<HashMap<String, LazyFrame>, Refusal> {
    let mut found = HashMap::new();

    for reference in checks.values().filter_map(|check| check.reference()) {
        let name = if reference == "previous" { dataset } else { reference };
        let mut manifest: Option<Arc<Manifest>> = workspace.snapshot(name)?;

        if let Some(model) = manifest.as_ref().and_then(|manifest| manifest.model.as_ref()) {
            let (trained, fingerprint) = model.trained_on.split_once('@').unwrap_or_default();
            manifest = workspace.store.manifest(trained, fingerprint)?;
        }

        if let Some(manifest) = manifest.filter(|manifest| manifest.output.is_some()) {
            found.insert(reference.to_owned(), workspace.store.scan(&manifest)?);
        }
    }

    Ok(found)
}

/// What each check needs to know, by its key.
pub fn aggregate(
    frame: LazyFrame,
    checks: &IndexMap<&str, &Check>,
    context: &Context,
) -> Result<HashMap<String, Found>, Refusal> {
    let (mut frame, mut rules) = (frame, Vec::new());

    for (key, check) in checks {
        if let Some(rule) = check.rule(context)? {
            rules.push(format!("({rule}) AS \"__{key}\""));
        }
    }

    if !rules.is_empty() {
        frame = sql::query([("self", frame)], &format!("SELECT *, {} FROM self", rules.join(", ")))?;
    }

    let wanted: Vec<(&str, String, Expr)> = checks
        .iter()
        .flat_map(|(key, check)| {
            check
                .aggregate(&format!("__{key}"))
                .into_iter()
                .map(move |(name, value)| (*key, name, value))
        })
        .collect();

    if wanted.is_empty() {
        return Ok(HashMap::new());
    }

    let columns: Vec<_> = wanted
        .iter()
        .enumerate()
        .map(|(place, (_, _, value))| value.clone().alias(place.to_string()))
        .collect();
    let row = frame
        .select(columns)
        .collect_with_engine(Engine::Streaming)?
        .unwrap_single();
    let mut found: HashMap<String, Found> = HashMap::new();

    for (place, (key, name, _)) in wanted.into_iter().enumerate() {
        let value = row.column(&place.to_string())?.get(0)?.into_static();
        found.entry(key.to_owned()).or_default().insert(name, value);
    }

    Ok(found)
}
