use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict};
use crate::Refusal;

/// A distribution stays close to a reference.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Drift {
    /// A model, for its training data, a dataset, or `previous`.
    against: String,
    #[serde(default = "usual")]
    #[schemars(extend("exclusiveMinimum" = 0))]
    max_psi: f64,
    /// Empty means every column both sides have.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    columns: Vec<String>,
}

const fn usual() -> f64 {
    0.2
}

impl Rule for Drift {
    fn reference(&self) -> Option<&str> {
        Some(&self.against)
    }

    fn verdict(&self, _: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        let Some(reference) = subject.references.get(&self.against) else {
            return Ok(Verdict::passed("nothing to compare with yet"));
        };
        let (before, after) = (
            reference.clone().collect_schema()?,
            subject.frame.clone().collect_schema()?,
        );
        let fits = |kind: &DataType| {
            kind.is_primitive_numeric()
                || kind.is_decimal()
                || matches!(
                    kind,
                    DataType::String | DataType::Boolean | DataType::Categorical(..) | DataType::Enum(..)
                )
        };
        let columns: Vec<_> = if self.columns.is_empty() {
            after
                .iter()
                .filter(|(name, kind)| before.contains(name) && fits(kind))
                .map(|(name, _)| name.to_string())
                .collect()
        } else {
            self.columns.clone()
        };
        let mut worst: Option<(f64, String)> = None;

        for column in columns {
            let score = stability(reference, &subject.frame, &column, &before)?;

            if worst.as_ref().is_none_or(|(highest, _)| score > *highest) {
                worst = Some((score, column));
            }
        }

        Ok(match worst {
            None => Verdict::passed("no shared column to compare"),
            Some((score, column)) => {
                Verdict::of(score <= self.max_psi, format!("{column} has PSI {score:.3}")).with(score)
            }
        })
    }
}

/// The population stability index. Nulls are a bucket of their own, and so is every new category.
fn stability(reference: &LazyFrame, frame: &LazyFrame, column: &str, schema: &Schema) -> Result<f64, Refusal> {
    let numeric = schema
        .get(column)
        .is_some_and(|kind| kind.is_primitive_numeric() || kind.is_decimal());
    let bucket = if numeric {
        // NaN counts as null, or it would land in the highest bucket.
        let number = col(column).cast(DataType::Float64).fill_nan(lit(NULL));
        let tenths = (1..10).map(|tenth| {
            number
                .clone()
                .quantile(lit(f64::from(tenth) / 10.0), QuantileMethod::Nearest)
                .alias(tenth.to_string())
        });
        let found = reference.clone().select(tenths.collect::<Vec<_>>()).collect()?;
        let mut breaks: Vec<f64> = found
            .columns()
            .iter()
            .filter_map(|column| column.get(0).ok()?.extract::<f64>())
            .collect();
        breaks.sort_unstable_by(f64::total_cmp);
        breaks.dedup();

        number
            .cut(breaks, None::<Vec<&str>>, false, false)
            .cast(DataType::String)
    } else {
        col(column).cast(DataType::String)
    };
    let shares = |side: &LazyFrame, name: &str| {
        let counts = side
            .clone()
            .group_by([bucket.clone().alias("bucket")])
            .agg([len().alias("rows")]);

        counts.select([col("bucket"), col("rows").true_div(col("rows").sum()).alias(name)])
    };
    let floor = |name: &str| col(name).fill_null(lit(0.0)).clip_min(lit(1e-4));
    let (before, after) = (floor("before"), floor("after"));
    let index = ((after.clone() - before.clone()) * after.true_div(before).log(lit(std::f64::consts::E))).sum();
    let found = shares(reference, "before")
        .join_builder()
        .with(shares(frame, "after"))
        .on([col("bucket")])
        .how(JoinType::Full)
        .join_nulls(true)
        .finish()?
        .select([index.alias("index")])
        .collect()?;

    Ok(found.column("index")?.get(0)?.extract().unwrap_or_default())
}
