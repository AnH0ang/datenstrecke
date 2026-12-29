use std::collections::HashMap;

use indexmap::{IndexMap, IndexSet};

use super::Definitions;
use crate::flow::Holds;
use crate::python::Functions;
use crate::transforms::Signature;

/// What follows from the definitions of a project.
#[derive(Clone, Debug)]
pub struct Graph {
    /// Dataset to the transform that writes it, and through which port.
    pub origins: HashMap<String, (String, String)>,
    pub signatures: HashMap<String, Signature>,
    pub holds: HashMap<String, Holds>,
    /// Every node to what it comes from.
    pub needs: IndexMap<String, Vec<String>>,
    /// Every node to what reads it.
    pub readers: HashMap<String, Vec<String>>,
    /// Step to the steps it reads from.
    pub edges: IndexMap<String, Vec<String>>,
    /// The steps in the order in which they can run, or the ones that read each other.
    pub order: Result<Vec<String>, Vec<String>>,
}

impl Default for Graph {
    fn default() -> Self {
        Self::new(&Definitions::default(), &Functions::new())
    }
}

impl Graph {
    pub fn new(definitions: &Definitions, functions: &Functions) -> Self {
        let Definitions { datasets, transforms } = definitions;
        let mut origins: HashMap<String, (String, String)> = HashMap::new();

        for (name, transform) in transforms {
            for (port, dataset) in transform.outputs() {
                origins
                    .entry(dataset.clone())
                    .or_insert_with(|| (name.clone(), port.clone()));
            }
        }

        let signatures: HashMap<_, _> = transforms
            .iter()
            .map(|(name, transform)| (name.clone(), transform.signature(functions)))
            .collect();
        let holds = origins
            .iter()
            .filter_map(|(dataset, (writer, port))| {
                Some((dataset.clone(), *signatures[writer].outputs.as_ref()?.get(port)?))
            })
            .collect();
        let mut needs: IndexMap<String, Vec<String>> = datasets
            .keys()
            .map(|name| {
                (
                    name.clone(),
                    origins
                        .get(name)
                        .map(|(writer, _)| writer.clone())
                        .into_iter()
                        .collect(),
                )
            })
            .collect();

        for (name, transform) in transforms {
            let inputs: IndexSet<_> = transform
                .inputs()
                .values()
                .filter(|name| datasets.contains_key(*name))
                .cloned()
                .collect();
            needs.insert(name.clone(), inputs.into_iter().collect());
        }

        let mut readers: HashMap<String, Vec<String>> = HashMap::new();

        for (node, needs) in &needs {
            for need in needs {
                readers.entry(need.clone()).or_default().push(node.clone());
            }
        }

        let step_of = |dataset: &String| {
            origins
                .get(dataset)
                .map_or_else(|| dataset.clone(), |(writer, _)| writer.clone())
        };
        let mut edges: IndexMap<String, Vec<String>> = datasets
            .keys()
            .filter(|name| !origins.contains_key(*name))
            .map(|name| (name.clone(), Vec::new()))
            .collect();

        for name in transforms.keys() {
            let steps: IndexSet<_> = needs[name].iter().map(step_of).collect();
            edges.insert(name.clone(), steps.into_iter().collect());
        }

        let order = sorted(&edges);

        Self {
            origins,
            signatures,
            holds,
            needs,
            readers,
            edges,
            order,
        }
    }
}

/// Every step after the steps it reads from, or the steps of the first cycle.
fn sorted(edges: &IndexMap<String, Vec<String>>) -> Result<Vec<String>, Vec<String>> {
    #[derive(Clone, Copy, PartialEq, Eq)]
    enum Seen {
        Open,
        Done,
    }

    let mut seen: HashMap<&str, Seen> = HashMap::new();
    let mut order = Vec::with_capacity(edges.len());

    for start in edges.keys() {
        if seen.contains_key(start.as_str()) {
            continue;
        }

        // A chain of steps can be long, so it is followed with a list and not with calls.
        let mut path: Vec<(&str, usize)> = vec![(start, 0)];
        seen.insert(start, Seen::Open);

        while let Some((name, next)) = path.last_mut() {
            let name = *name;
            let need = edges.get(name).and_then(|needs| needs.get(*next));
            *next += 1;

            match need {
                None => {
                    seen.insert(name, Seen::Done);
                    order.push(name.to_owned());
                    path.pop();
                }
                Some(need) => match seen.get(need.as_str()) {
                    Some(Seen::Done) => {}
                    Some(Seen::Open) => {
                        let from = path.iter().position(|(name, _)| *name == need).unwrap_or_default();
                        let mut cycle: Vec<_> = path[from..].iter().map(|(name, _)| (*name).to_owned()).collect();
                        // It is told in the direction in which the data flows.
                        cycle.push(need.clone());
                        cycle.reverse();

                        return Err(cycle);
                    }
                    None => {
                        seen.insert(need, Seen::Open);
                        path.push((need, 0));
                    }
                },
            }
        }
    }

    Ok(order)
}

/// Everything that can be reached from a node, without the node.
pub fn reached<'a>(start: &str, following: impl Fn(&str) -> &'a [String]) -> IndexSet<String> {
    let mut found = IndexSet::new();
    let mut pending = following(start).to_vec();

    while let Some(name) = pending.pop() {
        if found.insert(name.clone()) {
            pending.extend(following(&name).iter().cloned());
        }
    }

    found
}

#[cfg(test)]
mod tests {
    use super::*;

    fn edges(pairs: &[(&str, &[&str])]) -> IndexMap<String, Vec<String>> {
        pairs
            .iter()
            .map(|(name, needs)| ((*name).to_owned(), needs.iter().map(ToString::to_string).collect()))
            .collect()
    }

    #[test]
    fn a_step_comes_after_what_it_reads() {
        let order = sorted(&edges(&[("c", &["b", "a"]), ("b", &["a"]), ("a", &[]), ("d", &["c"])])).unwrap();

        assert_eq!(order, ["a", "b", "c", "d"]);
    }

    #[test]
    fn steps_that_read_each_other_are_named() {
        let cycle = sorted(&edges(&[
            ("start", &[]),
            ("a", &["start", "b"]),
            ("b", &["c"]),
            ("c", &["a"]),
        ]))
        .unwrap_err();

        assert_eq!(cycle, ["a", "c", "b", "a"]);
    }
}
