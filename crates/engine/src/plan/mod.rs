//! A build is planned as data first. The plan depends only on definitions, parameters, sources and snapshots.

mod fingerprint;

use std::collections::{HashMap, HashSet};

use indexmap::{IndexMap, IndexSet};
use jiff::Timestamp;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use fingerprint::{fingerprint_of, parts_of, sources_of};

use crate::Refusal;
use crate::flow::{Duration, Holds};
use crate::names::listed;
use crate::project::Project;
use crate::store::Parts;
use crate::verify::checks_open;
use crate::workspace::Workspace;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    Build,
    Reuse,
    /// It keeps no snapshot, and runs inside of what reads it.
    Inline,
    /// It does not run, whatever is stale.
    Keep,
}

/// One unit of work: a transform with the datasets it writes, or a dataset that is read from its connection.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Step {
    pub node: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub outputs: Vec<String>,
    /// The outputs that keep a snapshot.
    #[serde(default)]
    pub stored: Vec<String>,
    pub action: Action,
    pub reason: String,
    pub fingerprint: String,
    pub needs: Vec<String>,
    pub pool: String,
    #[serde(default)]
    pub timeout: Option<Duration>,
    pub retries: u32,
    #[serde(default)]
    pub parts: Parts,
    /// Nothing is left to do: the pointers are there and every check has passed.
    #[serde(default)]
    pub settled: bool,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Plan {
    pub environment: String,
    pub run_date: String,
    pub params: IndexMap<String, Value>,
    /// The steps that were asked for.
    pub targets: Vec<String>,
    #[serde(default)]
    pub force: bool,
    pub steps: Vec<Step>,
}

impl Plan {
    pub fn work(&self) -> impl Iterator<Item = &Step> {
        self.steps.iter().filter(|step| !step.settled)
    }

    /// The work that trains a model or asks one, except for steps of the project, which have a process of their own.
    pub fn models<'a>(&'a self, project: &'a Project) -> impl Iterator<Item = &'a Step> {
        self.work().filter(|step| {
            project
                .transforms()
                .get(&step.node)
                .filter(|transform| transform.tag() != "python")
                .is_some_and(|transform| {
                    let mut datasets = transform.inputs().values().chain(transform.outputs().values());

                    datasets.any(|dataset| project.holds(dataset) == Holds::Model)
                })
        })
    }

    /// Dataset to the fingerprint that this plan gives it. One that stays without a snapshot has none.
    pub fn fingerprints(&self) -> HashMap<String, String> {
        self.steps
            .iter()
            .filter(|step| !step.fingerprint.is_empty())
            .flat_map(|step| {
                step.outputs
                    .iter()
                    .map(|output| (output.clone(), step.fingerprint.clone()))
            })
            .collect()
    }

    pub fn step(&self, node: &str) -> Option<&Step> {
        self.steps.iter().find(|step| step.node == node)
    }

    pub fn forced(&self, node: &str) -> bool {
        self.force && self.targets.iter().any(|target| target == node)
    }
}

/// The steps behind datasets, transforms and flow files, as `flows/model.yaml` or `model`. Empty is everything.
///
/// With a plus at its end, as in `orders+`, a target also stands for everything that comes from it.
pub fn targets_resolve(project: &Project, targets: &[String]) -> Result<Vec<String>, Refusal> {
    let asked = || project.order().iter().filter(|name| !project.explicit(name));

    if targets.is_empty() {
        return Ok(asked().cloned().collect());
    }

    let mut found: IndexSet<String> = IndexSet::new();

    for target in targets {
        let name = target.strip_suffix('+').unwrap_or(target);
        let flow = std::path::Path::new(name)
            .extension()
            .is_some_and(|extension| extension == "yaml");
        let file = if flow {
            name.to_owned()
        } else {
            format!("flows/{name}.yaml")
        };
        let nodes: Vec<String> = if project.is_node(name) {
            vec![name.to_owned()]
        } else if project.has_file(&file) {
            project
                .order()
                .iter()
                .filter(|step| project.file_of(step) == file)
                .cloned()
                .collect()
        } else {
            let message = format!("No dataset, transform or flow {name}");

            return Err(Refusal::new(message).with_code("unknown_node"));
        };
        found.extend(nodes.iter().map(|node| project.step_of(node).to_owned()));

        if target.ends_with('+') {
            let after: HashSet<String> = nodes
                .iter()
                .flat_map(|start| project.descendants(start))
                .map(|node| project.step_of(&node).to_owned())
                .collect();
            // What runs only on request is not asked for by asking for what it reads.
            found.extend(asked().filter(|step| after.contains(*step)).cloned());
        }
    }

    Ok(found.into_iter().collect())
}

pub fn create(workspace: &Workspace, targets: &[String], force: bool, now: Timestamp) -> Result<Plan, Refusal> {
    let project = &workspace.project;

    if let Some(error) = project.errors().find(|error| error.code == "cycle") {
        return Err(Refusal::new(&error.message).with_code("cycle"));
    }

    let asked = targets_resolve(project, targets)?;
    workspace.store.manifests(
        workspace
            .current
            .iter()
            .map(|(node, fingerprint)| (node.as_str(), fingerprint.as_str())),
    )?;
    let held = steps_held(workspace, &asked)?;
    // What is needed stops at the steps that are held: nothing above them has to be current.
    let (mut needed, mut pending) = (HashSet::new(), asked.clone());

    while let Some(name) = pending.pop() {
        if !held.contains_key(&name) {
            pending.extend(
                project
                    .upstream(&name)
                    .iter()
                    .filter(|need| !needed.contains(*need))
                    .cloned(),
            );
        }

        needed.insert(name);
    }

    let order: Vec<&String> = project.order().iter().filter(|name| needed.contains(*name)).collect();
    let sources = sources_of(
        workspace,
        order.iter().copied().filter(|name| !held.contains_key(*name)),
        now,
    )?;
    let mut fingerprints: HashMap<&str, (String, Parts)> = HashMap::new();

    for name in &order {
        let found = if held.contains_key(*name) {
            let stored = stored_outputs(project, name);
            let current = stored
                .first()
                .and_then(|output| workspace.current.get(output))
                .cloned()
                .unwrap_or_default();

            (current, Parts::default())
        } else {
            let read = project
                .needs(name)
                .iter()
                .filter(|_| project.transforms().contains_key(*name));
            let inputs = read
                .map(|dataset| (dataset.clone(), fingerprints[project.step_of(dataset)].0.clone()))
                .collect();
            let parts = parts_of(workspace, name, inputs, sources.get(*name))?;

            (fingerprint_of(&parts), parts)
        };
        fingerprints.insert(name, found);
    }

    let planner = Planner {
        workspace,
        force,
        asked: &asked,
        held: &held,
    };
    planner.fetch(&order, &fingerprints)?;
    let mut steps: IndexMap<String, Step> = IndexMap::new();

    for name in order {
        let (fingerprint, parts) = fingerprints.remove(name.as_str()).unwrap_or_default();
        let step = planner.step(name, fingerprint, parts, &steps)?;
        steps.insert(name.clone(), step);
    }

    Ok(Plan {
        environment: workspace.context.environment.clone(),
        run_date: workspace.context.run_date.clone(),
        params: workspace
            .context
            .params
            .iter()
            .map(|(name, value)| (name.clone(), value.json()))
            .collect(),
        targets: asked,
        force,
        steps: steps.into_values().collect(),
    })
}

fn stored_outputs(project: &Project, name: &str) -> Vec<String> {
    project
        .outputs(name)
        .into_iter()
        .filter(|output| project.stored(output))
        .map(str::to_owned)
        .collect()
}

/// The steps that do not run, whatever is stale, each with the reason. Their readers get the current snapshots.
fn steps_held(workspace: &Workspace, asked: &[String]) -> Result<HashMap<String, String>, Refusal> {
    let project = &workspace.project;
    let mut held = HashMap::new();
    // Steps that leave nothing to read, each with the disabled step that is to blame.
    let mut missing: HashMap<&str, String> = HashMap::new();

    for name in project.order() {
        let mut blamed = project
            .upstream(name)
            .iter()
            .find_map(|need| missing.get(need.as_str()).cloned());
        let stored = stored_outputs(project, name);
        let mut readable = !stored.is_empty();

        for output in &stored {
            readable = readable && workspace.snapshot(output)?.is_some();
        }

        if !project.enabled(name) {
            held.insert(name.clone(), "disabled".to_owned());
            blamed = Some(name.clone());
        } else if let Some(blamed) = &blamed {
            held.insert(
                name.clone(),
                format!("needs {blamed}, which is disabled and was never built"),
            );
        } else if project.explicit(name) && !asked.contains(name) && readable {
            held.insert(name.clone(), "rebuilt only on request".to_owned());
        }

        if let Some(blamed) = blamed.filter(|_| !readable) {
            missing.insert(name, blamed);
        }
    }

    Ok(held)
}

struct Planner<'a> {
    workspace: &'a Workspace,
    force: bool,
    asked: &'a [String],
    held: &'a HashMap<String, String>,
}

impl Planner<'_> {
    /// Reads all manifests that the steps are going to ask for, at the same time.
    fn fetch(&self, order: &[&String], fingerprints: &HashMap<&str, (String, Parts)>) -> Result<(), Refusal> {
        let stored: Vec<(String, &str)> = order
            .iter()
            .flat_map(|name| {
                let fingerprint = fingerprints[name.as_str()].0.as_str();
                stored_outputs(&self.workspace.project, name)
                    .into_iter()
                    .map(move |output| (output, fingerprint))
            })
            .collect();

        self.workspace.store.manifests(
            stored
                .iter()
                .map(|(output, fingerprint)| (output.as_str(), *fingerprint)),
        )
    }

    fn new_step(&self, name: &str, action: Action, reason: String, fingerprint: String) -> Step {
        let project = &self.workspace.project;
        let shared = project
            .transforms()
            .get(name)
            .map(|transform| transform.shared.clone())
            .unwrap_or_default();

        Step {
            node: name.to_owned(),
            kind: project.type_of(name).to_owned(),
            outputs: project.outputs(name).into_iter().map(str::to_owned).collect(),
            stored: stored_outputs(project, name),
            action,
            reason,
            fingerprint,
            needs: Vec::new(),
            pool: shared.pool,
            timeout: shared.timeout,
            retries: shared.retries,
            parts: Parts::default(),
            settled: false,
        }
    }

    /// What has to happen to a step, after `steps`, which are the ones it reads from.
    fn step(
        &self,
        name: &str,
        fingerprint: String,
        parts: Parts,
        steps: &IndexMap<String, Step>,
    ) -> Result<Step, Refusal> {
        if let Some(reason) = self.held.get(name) {
            return Ok(Step {
                settled: true,
                ..self.new_step(name, Action::Keep, reason.clone(), fingerprint)
            });
        }

        let (project, store) = (&self.workspace.project, &self.workspace.store);
        let stored = stored_outputs(project, name);
        let manifests = stored.iter().map(|output| store.manifest(output, &fingerprint));
        let manifests: Vec<_> = manifests.collect::<Result<_, _>>()?;
        let built = manifests.iter().all(Option::is_some);
        let forced = self.force && self.asked.iter().any(|asked| asked == name);
        let (action, reason, settled) = if stored.is_empty() {
            let reason = if project.transforms().contains_key(name) {
                "keeps no snapshot"
            } else {
                "read in place"
            };

            (Action::Inline, reason.to_owned(), true)
        } else if forced || !built {
            let reason = if built {
                "forced".to_owned()
            } else {
                self.reason(&stored[0], &parts, steps)?
            };

            (Action::Build, reason, false)
        } else {
            let here = stored
                .iter()
                .all(|output| self.workspace.current.get(output) == Some(&fingerprint));
            let open: Vec<usize> = manifests
                .par_iter()
                .flatten()
                .map(|manifest| checks_open(self.workspace, manifest))
                .collect::<Result<_, _>>()?;
            let waiting: usize = open.into_iter().sum();
            let reason = match waiting {
                0 if here => "current".to_owned(),
                0 => "already built with this definition".to_owned(),
                1 => "1 check to run".to_owned(),
                count => format!("{count} checks to run"),
            };

            (Action::Reuse, reason, here && waiting == 0)
        };
        // The nearest steps upstream that are steps of their own. One that is inlined runs inside its readers.
        let mut needs = IndexSet::new();

        for upstream in project.upstream(name) {
            match steps.get(upstream) {
                Some(step) if step.action == Action::Inline => needs.extend(step.needs.iter().cloned()),
                _ => _ = needs.insert(upstream.clone()),
            }
        }

        Ok(Step {
            needs: needs.into_iter().collect(),
            parts,
            settled,
            ..self.new_step(name, action, reason, fingerprint)
        })
    }

    /// What is different from the current snapshot, in the words of the person who changed it.
    fn reason(&self, output: &str, parts: &Parts, steps: &IndexMap<String, Step>) -> Result<String, Refusal> {
        let Some(manifest) = self.workspace.snapshot(output)? else {
            return Ok("never built".to_owned());
        };
        let before = &manifest.parts;
        let mut reasons: Vec<String> = [
            ("definition changed", parts.definition != before.definition),
            ("source changed", parts.source != before.source),
            ("code changed", parts.code != before.code),
            ("dependencies changed", parts.lock != before.lock),
        ]
        .into_iter()
        .filter(|(_, changed)| *changed)
        .map(|(text, _)| text.to_owned())
        .collect();

        for (variable, value) in &parts.variables {
            if before.variables.get(variable).is_some_and(|before| before != value) {
                reasons.push(format!("{} changed to {value}", variable.trim_start_matches("params.")));
            }
        }

        let changed = parts
            .inputs
            .iter()
            .filter(|(need, fingerprint)| before.inputs.get(*need) != Some(fingerprint));
        // A dataset without a snapshot has none to rebuild, so the reason is that it changed.
        let (read, rebuilt): (Vec<_>, Vec<_>) = changed.map(|(need, _)| need).partition(|need| {
            steps
                .get(self.workspace.project.step_of(need))
                .is_some_and(|step| step.action == Action::Inline)
        });

        if !rebuilt.is_empty() {
            reasons.push(format!("upstream rebuilt: {}", listed(&rebuilt)));
        }

        if !read.is_empty() {
            reasons.push(format!("upstream changed: {}", listed(&read)));
        }

        Ok(if reasons.is_empty() {
            "snapshot missing".to_owned()
        } else {
            reasons.join("; ")
        })
    }
}
