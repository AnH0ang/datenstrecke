//! What a query and an op of its own have in common: ops that are applied to the input `data`, one after the other.

use indexmap::IndexMap;
use polars::prelude::*;

use super::ports::DATA;
use super::{Frames, Known, Reads, Trial, Wiring};
use crate::expression::Context;
use crate::ops::{Kit, Op};
use crate::trace::Rows;
use crate::{Refusal, sql};

/// An op, and its place in the definition, where its errors are shown.
pub struct Placed<'a> {
    pub place: String,
    pub op: &'a Op,
}

pub fn compile(steps: &[Placed<'_>], reads: &Reads<'_>) -> Result<Frames, Refusal> {
    let kit = Kit {
        inputs: &reads.frames,
        context: reads.context,
        written: false,
    };
    let mut rows = Rows::new(kit.input(DATA)?, "lf");
    let mut others = Frames::new();

    for Placed { place, op } in steps {
        let step = || {
            let aside = op.aside(&rows, &kit)?;
            let next = if op.enabled {
                op.apply(rows.clone(), &kit)?
            } else {
                rows.clone()
            };

            Ok((aside, next))
        };
        let (aside, next) = step().map_err(|error: Refusal| within(place, error))?;
        others.extend(aside.into_iter().map(|(port, rows)| (port, rows.frame)));
        rows = next;
    }

    Ok(result(rows.frame, others))
}

pub fn check(steps: &[Placed<'_>], trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
    let kit = Kit {
        inputs: &trial.frames,
        context: trial.context,
        written: false,
    };
    let mut rows = Rows::new(kit.input(DATA)?, "lf");
    let mut others = Frames::new();
    trial.stages.push((*rows.frame.collect_schema()?).clone());

    for Placed { place, op } in steps {
        let step = || {
            let aside = op.aside(&rows, &kit)?;
            // Running the step on no rows finds type errors that the schema does not show.
            let next = if op.enabled {
                op.apply(rows.clone(), &kit)?.frame.collect()?.lazy()
            } else {
                rows.frame.clone()
            };

            Ok((aside, next))
        };
        let (aside, next) = step().map_err(|error: Refusal| {
            let error = if error.field.is_empty() {
                error.at(broken(op, &rows.frame, kit.context))
            } else {
                error
            };

            within(place, error)
        })?;
        others.extend(aside.into_iter().map(|(port, rows)| (port, rows.frame)));

        if op.enabled && !op.settled() {
            // Only the data tells the columns from here on.
            return Ok(others
                .into_iter()
                .map(|(port, frame)| (port, Known::Table(frame)))
                .collect());
        }

        rows = Rows::new(next, "lf");
        trial.stages.push((*rows.frame.collect_schema()?).clone());
    }

    Ok(result(rows.frame, others)
        .into_iter()
        .map(|(port, frame)| (port, Known::Table(frame)))
        .collect())
}

fn result(frame: LazyFrame, others: Frames) -> Frames {
    let mut found = Frames::from([(DATA.to_owned(), frame)]);
    found.extend(others);
    found
}

fn within(place: &str, error: Refusal) -> Refusal {
    let field = [place, &error.field]
        .into_iter()
        .filter(|part| !part.is_empty())
        .collect::<Vec<_>>()
        .join(".");

    error.at(field)
}

/// The place of the one expression that fails, so that the error lands on its line.
fn broken(op: &Op, frame: &LazyFrame, context: &Context) -> String {
    let works = |expression: &str| {
        let rendered = context.render(expression)?;
        let statement = format!("SELECT {rendered} AS x FROM self");

        Ok::<_, Refusal>(sql::query([("self", frame.clone())], &statement)?.collect()?)
    };

    op.expressions()
        .into_iter()
        .find_map(|(place, expression)| works(&expression).err().map(|_| place))
        .unwrap_or_default()
}

/// The steps as the lines of a Python function.
pub fn body(steps: &[Placed<'_>], wiring: &Wiring, context: &Context) -> Result<Vec<String>, Refusal> {
    // What is written down is recorded while the same calls are made. No row is needed for that.
    let inputs: Frames = wiring
        .inputs
        .keys()
        .map(|port| (port.clone(), DataFrame::empty().lazy()))
        .collect();
    let kit = Kit {
        inputs: &inputs,
        context,
        written: true,
    };
    let mut lines = vec![format!("    lf = {DATA}")];
    let several = wiring.outputs.len() > 1 || !wiring.outputs.contains_key(DATA);

    for Placed { place, op } in steps {
        let rows = || Rows::new(DataFrame::empty().lazy(), "lf");

        if op.enabled {
            lines.extend(op.comment.lines().map(|line| format!("    # {line}")));
        }

        for (port, rows) in op.aside(&rows(), &kit).map_err(|error| within(place, error))? {
            lines.push(format!("    others[{}] = {}", crate::trace::text(&port), rows.code));
        }

        if op.enabled {
            lines.push(format!(
                "    lf = {}",
                op.apply(rows(), &kit).map_err(|error| within(place, error))?.code
            ));
        }
    }

    if several {
        lines.insert(0, "    others = {}".to_owned());
        lines.push(format!("    return {{\"{DATA}\": lf, **others}}"));
    } else {
        lines.push("    return lf".to_owned());
    }

    Ok(lines)
}
