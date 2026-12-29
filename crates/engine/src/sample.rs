//! Which rows of its inputs a preview reads.

use std::collections::{BTreeSet, HashMap, HashSet};

use polars::prelude::*;
use serde::{Deserialize, Serialize};

use crate::expression::Context;
use crate::names::column_missing;
use crate::ops::kit::named;
use crate::transforms::Frames;
use crate::{Refusal, sql};

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    #[default]
    First,
    Last,
    Random,
    Key,
    Filter,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Sample {
    pub kind: Kind,
    /// For `key` the column whose values stay complete, for `filter` a Polars SQL expression.
    pub by: String,
}

const PLACE: &str = "__place";
const ROW: &str = "__row";

impl Sample {
    /// The columns that an input must have to be sampled this way.
    fn columns(&self, context: &Context) -> Result<BTreeSet<String>, Refusal> {
        Ok(match self.kind {
            Kind::Key => BTreeSet::from([self.by.clone()]),
            Kind::Filter => {
                let expression = sql::expression(&context.render(&self.by)?)?;

                expression
                    .meta()
                    .root_names()
                    .into_iter()
                    .map(|name| name.to_string())
                    .collect()
            }
            _ => BTreeSet::new(),
        })
    }

    /// About `limit` rows of each input. One that lacks the columns gives its first rows.
    pub fn take(&self, inputs: Frames, limit: u32, context: &Context) -> Result<Frames, Refusal> {
        let wanted = self.columns(context)?;
        let mut known: HashMap<String, HashSet<String>> = HashMap::new();

        if !wanted.is_empty() {
            for (port, frame) in &inputs {
                let schema = frame.clone().collect_schema()?;
                known.insert(port.clone(), schema.iter_names().map(ToString::to_string).collect());
            }

            if !known
                .values()
                .any(|columns| wanted.iter().all(|name| columns.contains(name)))
            {
                let every: BTreeSet<_> = known.values().flatten().collect();
                let missing = wanted
                    .iter()
                    .find(|name| !every.contains(name))
                    .or_else(|| wanted.first());
                let every: Vec<_> = every.into_iter().collect();

                return Err(Refusal::new(column_missing(missing.map_or("", String::as_str), &every)));
            }
        }

        inputs
            .into_iter()
            .map(|(port, frame)| {
                let fits = wanted
                    .iter()
                    .all(|name| known.get(&port).is_some_and(|columns| columns.contains(name)));
                let frame = if fits {
                    self.cut(frame, limit, context)?
                } else {
                    frame.limit(limit)
                };

                Ok((port, frame))
            })
            .collect()
    }

    fn cut(&self, frame: LazyFrame, limit: u32, context: &Context) -> Result<LazyFrame, Refusal> {
        Ok(match self.kind {
            Kind::First => frame.limit(limit),
            Kind::Last => frame.tail(limit),
            // The same rows each time, so that a preview changes only with the steps. Only these are held in memory.
            Kind::Random => frame
                .with_row_index(ROW, None)
                .with_columns([col(ROW).hash(0).alias(PLACE)])
                .sort([PLACE], SortMultipleOptions::default())
                .limit(limit)
                .drop(named(&[PLACE, ROW], true)),
            // In the order of the hash, inputs of different sizes agree on their first keys, so joins find them.
            Kind::Key => {
                let place = || col(self.by.as_str()).cast(DataType::String).hash(0);
                let last = frame
                    .clone()
                    .select([place().alias(PLACE)])
                    .sort([PLACE], SortMultipleOptions::default())
                    .limit(limit)
                    .select([col(PLACE).max()])
                    .collect()?;
                let last = last.column(PLACE)?.get(0)?.extract::<u64>().unwrap_or_default();

                frame.filter(place().lt_eq(lit(last)))
            }
            Kind::Filter => {
                let statement = format!("SELECT * FROM self WHERE {}", context.render(&self.by)?);

                sql::query([("self", frame)], &statement)?.limit(limit)
            }
        })
    }
}
