//! What only shows once all files are read: wiring, kinds, cycles and trigger targets.

use super::{Diagnostic, Project, Section};
use crate::Refusal;
use crate::flow::place::Mode;
use crate::flow::{Dataset, Holds, MANIFEST};
use crate::names::{listed, suggest};
use crate::transforms::Transform;

pub fn diagnostics(project: &Project) -> Vec<Diagnostic> {
    let mut found = Found {
        project,
        diagnostics: Vec::new(),
    };

    for (name, transform) in project.transforms() {
        found.outputs(name, transform);
        found.inputs(name, transform);
    }

    for (name, dataset) in project.datasets() {
        found.dataset(name, dataset);
    }

    if let Err(cycle) = &project.graph.order {
        let message = format!("These nodes read each other: {}", cycle.join(" → "));
        found.refuse(&cycle[0], &Refusal::new(message).with_code("cycle"));
    }

    found.notes();
    found.triggers();

    found.diagnostics
}

struct Found<'a> {
    project: &'a Project,
    diagnostics: Vec<Diagnostic>,
}

impl Found<'_> {
    fn refuse(&mut self, node: &str, error: &Refusal) {
        self.diagnostics.push(self.project.diagnostic(node, error));
    }

    fn unknown_dataset(&self, name: &str) -> String {
        let known: Vec<_> = self.project.datasets().keys().collect();

        format!("No dataset {name}{}", suggest(name, &known, ""))
    }

    fn outputs(&mut self, name: &str, transform: &Transform) {
        let Some(signature) = self.project.signature(name) else {
            return;
        };

        for problem in transform.problems() {
            self.refuse(name, &problem);
        }

        for (port, dataset) in transform.outputs() {
            let at = format!("outputs.{port}");

            if self.project.transforms().contains_key(dataset) {
                let message = format!("{dataset} is the name of a transform");
                self.refuse(name, &Refusal::new(message).at(&at).with_code("duplicate"));
            } else if let Some((writer, first)) = self.project.origin(dataset)
                && (writer, first) != (name, port.as_str())
            {
                let message = format!("{dataset} is already written by {writer}");
                self.refuse(name, &Refusal::new(message).at(&at).with_code("duplicate"));
            }

            if let Some(gives) = signature.outputs.as_ref().filter(|gives| !gives.contains_key(port)) {
                let mut known: Vec<&str> = gives.keys().map(String::as_str).collect();
                known.extend(signature.spare.iter().filter(|port| !gives.contains_key(**port)));
                let known = if known.is_empty() {
                    "none".to_owned()
                } else {
                    listed(&known)
                };
                let message = format!(
                    "A {} transform has no output {port}. It gives: {known}",
                    transform.tag()
                );
                self.refuse(name, &Refusal::new(message).at(&at));
            }
        }

        for port in signature.outputs.iter().flat_map(|gives| gives.keys()) {
            if !transform.outputs().contains_key(port) {
                self.refuse(
                    name,
                    &Refusal::new(format!("The output {port} has no dataset")).at("outputs"),
                );
            }
        }
    }

    fn inputs(&mut self, name: &str, transform: &Transform) {
        let Some(signature) = self.project.signature(name) else {
            return;
        };

        for (port, dataset) in transform.inputs() {
            let at = format!("inputs.{port}");
            let wanted = signature.inputs.get(port).copied().or(signature.more);

            if wanted.is_none() {
                let takes: Vec<_> = signature.inputs.keys().collect();
                let takes = if takes.is_empty() {
                    "none".to_owned()
                } else {
                    listed(&takes)
                };
                let message = format!("A {} transform has no input {port}. It takes: {takes}", transform.tag());
                self.refuse(name, &Refusal::new(message).at(&at));
            }

            let Some(spec) = self.project.datasets().get(dataset) else {
                // An entry that is there but broken has an error of its own.
                if self
                    .project
                    .entries
                    .get(dataset)
                    .is_none_or(|entry| entry.section == Section::Transforms)
                {
                    let message = self.unknown_dataset(dataset);
                    self.refuse(name, &Refusal::new(message).at(&at).with_code("unknown_node"));
                }

                continue;
            };
            let holds = self.project.holds(dataset);

            if let Some(kind) = wanted.and_then(|port| port.holds).filter(|kind| *kind != holds) {
                let message = format!(
                    "{dataset} is {}, but the input {port} takes {}",
                    holds.article(),
                    kind.article()
                );
                self.refuse(name, &Refusal::new(message).at(&at).with_code("wrong_kind"));
            }

            if spec.place.mode != Mode::Replace {
                let mode = spec.place.mode.name();
                let message =
                    format!("{dataset} is written with mode {mode}, so a snapshot holds one build and cannot be read");
                self.refuse(name, &Refusal::new(message).at(&at));
            }
        }

        for (port, wanted) in &signature.inputs {
            if wanted.required && !transform.inputs().contains_key(port) {
                self.refuse(name, &Refusal::new(format!("The input {port} is missing")).at("inputs"));
            }
        }

        for (field, port) in transform.mentions() {
            if !transform.inputs().contains_key(&port) {
                let known: Vec<_> = transform.inputs().keys().collect();
                let message = format!(
                    "No input {port}. Name it in inputs to read it here{}",
                    suggest(&port, &known, "")
                );
                self.refuse(name, &Refusal::new(message).at(field));
            }
        }
    }

    fn dataset(&mut self, name: &str, spec: &Dataset) {
        let (holds, stored) = (self.project.holds(name), self.project.stored(name));
        let writer = self.project.origin(name).map(|(writer, _)| writer.to_owned());

        if let Some(writer) = &writer {
            if spec.values.is_some() {
                let message = format!("{writer} writes {name}, so it cannot have values of its own");
                self.refuse(name, &Refusal::new(message).at("values"));
            }

            if spec.place.query.is_some() {
                let message =
                    format!("A query reads from a database, but {writer} writes {name}. Give a table or a path");
                self.refuse(name, &Refusal::new(message).at("query"));
            }

            if spec.stored == Some(false) && stored {
                let what = match holds {
                    _ if spec.external() => "An external dataset",
                    Holds::Table => "A table",
                    Holds::Model => "A model",
                    Holds::Evaluation => "An evaluation",
                };
                let message = format!("{what} always keeps a snapshot. Remove `stored: false`");
                self.refuse(name, &Refusal::new(message).at("stored"));
            }
        } else if !spec.external() && spec.values.is_none() {
            let message = format!(
                "Nothing writes {name}. Name it in the outputs of a transform, or give it a connection or values"
            );
            self.refuse(name, &Refusal::new(message).with_code("no_origin"));
        }

        for problem in spec.values.iter().flat_map(crate::flow::Values::problems) {
            let field = format!("values.{}", problem.field);
            self.refuse(name, &problem.at(field));
        }

        if !spec.checks.is_empty() && !stored {
            // A file that is read keeps no snapshot unless it is asked to. Anything else keeps one unless told not to.
            let fix = if spec.stored == Some(false) {
                "Remove `stored: false`"
            } else {
                "Set `stored: true`"
            };
            let message = format!("Checks need a snapshot. {fix}, or check a dataset that reads this one");
            self.refuse(name, &Refusal::new(message).at("checks"));
        }

        let known = writer.is_none_or(|writer| {
            self.project
                .signature(&writer)
                .is_some_and(|found| found.outputs.is_some())
        });

        for (index, check) in spec.checks.iter().enumerate() {
            if check.is_metric() && known && holds == Holds::Table {
                let message = "A metric check belongs to a model or an evaluation";
                self.refuse(name, &Refusal::new(message).at(format!("checks.{index}")));
            }

            if let Some(against) = check
                .reference()
                .filter(|name| *name != "previous" && !self.project.datasets().contains_key(*name))
            {
                let message = self.unknown_dataset(against);
                self.refuse(
                    name,
                    &Refusal::new(message).at(format!("checks.{index}.{}.against", check.tag())),
                );
            }
        }
    }

    fn notes(&mut self) {
        for (file, notes) in &self.project.notes {
            for (key, note) in notes {
                let Some(near) = &note.near else { continue };

                if !self.project.is_node(near) && !self.project.entries.contains_key(near) {
                    let known: Vec<_> = self.project.graph.needs.keys().collect();
                    let message = format!(
                        "The note stands beside {near}, which does not exist{}",
                        suggest(near, &known, "")
                    );
                    let error = Refusal::new(message).at(format!("notes.{key}.near"));
                    self.diagnostics
                        .push(self.project.diagnostic_in(file, &error).warning());
                }
            }
        }
    }

    fn triggers(&mut self) {
        for (key, trigger) in self.project.manifest.iter().flat_map(|manifest| &manifest.triggers) {
            for (index, target) in trigger.build.iter().enumerate() {
                if !self.project.is_node(target) {
                    let error = Refusal::new(self.unknown_dataset(target)).at(format!("triggers.{key}.build.{index}"));
                    self.diagnostics.push(self.project.diagnostic_in(MANIFEST, &error));
                }
            }
        }
    }
}
