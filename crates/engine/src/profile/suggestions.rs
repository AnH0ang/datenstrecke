//! Steps that fit the content of a column, each with what was found in it.

use polars::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use crate::expression::{Scalar, quoted};
use crate::learning::features::is_number;
use crate::numbers::{counted, general, grouped};
use crate::sql;
use crate::store::ColumnStats;

/// More than this many hide the ones that matter.
const MOST: usize = 4;
const YES: [(&str, &str); 4] = [("true", "false"), ("yes", "no"), ("y", "n"), ("ja", "nein")];

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Suggestion {
    pub title: String,
    pub reason: String,
    pub op: Value,
}

impl Suggestion {
    fn new(title: impl Into<String>, reason: impl Into<String>, op: Value) -> Self {
        Self {
            title: title.into(),
            reason: reason.into(),
            op,
        }
    }
}

/// The most useful ones first. `values` is the sample that the statistics describe.
pub fn of(values: &Series, stats: &ColumnStats) -> PolarsResult<Vec<Suggestion>> {
    let known = values.drop_nulls();
    let mut found = Vec::new();

    if !known.is_empty() {
        match values.dtype() {
            DataType::String => text(&known, stats, &mut found)?,
            kind if is_number(kind) => number(&known, stats, &mut found)?,
            kind if kind.is_temporal() => time(&known, stats, &mut found)?,
            DataType::List(_) => {
                let longest = one(&known, |column| column.list().len().max())?;
                let reason = format!("A list holds up to {longest} items");
                found.push(Suggestion::new(
                    "One row per item",
                    reason,
                    json!({ "explode": [stats.name] }),
                ));
            }
            _ => {}
        }
    }

    any(values, stats, &mut found)?;
    found.truncate(MOST);

    Ok(found)
}

/// A column name as SQL reads it, with quotes only where it needs them.
fn identifier(name: &str) -> String {
    let plain =
        sql::expression(name).is_ok_and(|expression| matches!(&expression, Expr::Column(found) if found == name));

    if plain { name.to_owned() } else { quoted(name) }
}

fn replaced(name: &str, expression: String) -> Value {
    json!({ "with_columns": Map::from_iter([(name.to_owned(), Value::String(expression))]) })
}

fn literal(text: &str) -> String {
    Scalar::Text(text.to_owned()).literal()
}

/// One whole number about a column.
fn one(values: &Series, measure: impl FnOnce(Expr) -> Expr) -> PolarsResult<i64> {
    let frame = values.clone().with_name("value".into()).into_frame().lazy();
    let found = frame
        .select([measure(col("value")).cast(DataType::Int64).alias("found")])
        .collect()?;

    Ok(found.column("found")?.get(0)?.extract().unwrap_or_default())
}

fn matching(values: &Series, pattern: &str) -> PolarsResult<i64> {
    one(values, |column| column.str().contains(lit(pattern), true).sum())
}

#[expect(
    clippy::too_many_lines,
    reason = "one suggestion after the other reads better than a table of closures"
)]
fn text(known: &Series, stats: &ColumnStats, found: &mut Vec<Suggestion>) -> PolarsResult<()> {
    let (name, column) = (stats.name.as_str(), identifier(&stats.name));
    let rows = i64::try_from(known.len()).unwrap_or(i64::MAX);
    let empty = matching(known, "^$")?;
    let filled = rows - empty;
    let (whole, number) = (
        matching(known, r"^[+-]?\d{1,18}$")?,
        matching(known, r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")?,
    );

    if filled > 0 && matching(known, r"^0\d")? == 0 && number * 10 >= filled * 9 {
        // A cast of all values is loud about a later one that does not fit. The other one is only for known misfits.
        let integers = whole == number;

        if number == rows {
            let mut casts = Map::new();
            casts.insert(name.to_owned(), if integers { "Int64" } else { "Float64" }.into());
            found.push(Suggestion::new(
                "Change to a number",
                "Every value is a number",
                json!({ "cast": casts }),
            ));
        } else {
            let op = replaced(
                name,
                format!("TRY_CAST({column} AS {})", if integers { "BIGINT" } else { "DOUBLE" }),
            );
            let reason = format!(
                "No number in {} of {} values, which become null",
                grouped(rows - number),
                grouped(rows)
            );
            found.push(Suggestion::new("Change to a number", reason, op));
        }
    } else if filled > 0 && matching(known, r"^\d{4}-\d{2}-\d{2}$")? == rows {
        let op = replaced(name, format!("CAST({column} AS DATE)"));
        found.push(Suggestion::new("Change to a date", "Every value is a date", op));
    } else if filled > 0 && matching(known, r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$")? == rows {
        let op = replaced(name, format!("CAST({column} AS TIMESTAMP)"));
        found.push(Suggestion::new(
            "Change to a time",
            "Every value is a date with a time",
            op,
        ));
    } else if filled > 0 && matching(known, r"^\d{1,2}\.\d{1,2}\.\d{4}$")? == rows {
        let op = replaced(name, format!("TO_DATE({column}, '%d.%m.%Y')"));
        found.push(Suggestion::new(
            "Change to a date",
            "Every value is a date such as 31.12.2026",
            op,
        ));
    }

    let spaced = matching(known, r"^\s|\s$")?;

    if spaced > 0 {
        let reason = format!("Outer spaces in {}", counted(spaced, "value", "values"));
        found.push(Suggestion::new(
            "Remove outer spaces",
            reason,
            replaced(name, format!("TRIM({column})")),
        ));
    }

    if empty > 0 {
        let reason = format!("Empty text in {}", counted(empty, "row", "rows"));
        found.push(Suggestion::new(
            "Turn empty texts into null",
            reason,
            replaced(name, format!("NULLIF({column}, '')")),
        ));
    }

    let words = known.str()?.to_lowercase().unique()?;
    let (distinct, written) = (words.len(), known.n_unique()?);

    if distinct < written {
        let variants = counted(i64::try_from(written - distinct).unwrap_or_default(), "value", "values");
        let reason = format!("{variants} written like another one, except for upper and lower case");
        found.push(Suggestion::new(
            "Write in lower case",
            reason,
            replaced(name, format!("LOWER({column})")),
        ));
    }

    for (yes, no) in YES {
        if distinct == 2 && words.iter().flatten().all(|word| word == yes || word == no) {
            let op = replaced(name, format!("LOWER({column}) = {}", literal(yes)));
            found.push(Suggestion::new(
                "Turn into true and false",
                format!("The only values are {yes} and {no}"),
                op,
            ));
        }
    }

    for sign in [";", "|"] {
        let several = one(known, |column| column.str().contains_literal(lit(sign)).sum())?;

        if several * 2 >= rows {
            let reason = format!("A {sign} in {} of {} values", grouped(several), grouped(rows));
            let op = replaced(name, format!("STRING_TO_ARRAY({column}, {})", literal(sign)));
            found.push(Suggestion::new(format!("Split at {sign} into a list"), reason, op));
        }
    }

    if matching(known, r"^[^@\s]+@[^@\s]+\.[^@\s]+$")? * 10 >= rows * 9 {
        let op = replaced(&format!("{name}_domain"), format!("SPLIT_PART({column}, '@', 2)"));
        found.push(Suggestion::new(
            "Take the domain",
            "The values are e-mail addresses",
            op,
        ));
    }

    if (2..=20).contains(&distinct) && known.len() >= 5 * distinct {
        let op = json!({ "group_by": { "by": [name], "agg": { "rows": "COUNT(*)" } } });
        found.push(Suggestion::new(
            "Count the rows per value",
            format!("There are only {distinct} values"),
            op,
        ));
    }

    Ok(())
}

fn number(known: &Series, stats: &ColumnStats, found: &mut Vec<Suggestion>) -> PolarsResult<()> {
    let (name, column) = (stats.name.as_str(), identifier(&stats.name));
    let decimals = known.cast(&DataType::Float64)?;
    let decimals = decimals.f64()?;

    if decimals.iter().flatten().all(|value| value == 0.0 || value == 1.0) && known.n_unique()? == 2 {
        let op = replaced(name, format!("{column} = 1"));
        found.push(Suggestion::new(
            "Turn into true and false",
            "The only values are 0 and 1",
            op,
        ));

        return Ok(());
    }

    if known.dtype().is_float()
        && decimals
            .iter()
            .flatten()
            .all(|value| value.is_finite() && value.fract() == 0.0)
    {
        let op = json!({ "cast": Map::from_iter([(name.to_owned(), json!("Int64"))]) });
        found.push(Suggestion::new(
            "Change to whole numbers",
            "No value has a fraction",
            op,
        ));
    }

    let (Some(low), Some(high)) = (stats.q25, stats.q75) else {
        return Ok(());
    };

    if low < high {
        // Three times the middle half is the usual bound for extreme values.
        let (least, most) = (low - 3.0 * (high - low), high + 3.0 * (high - low));
        let outside = decimals
            .iter()
            .flatten()
            .filter(|value| *value < least || *value > most)
            .count();

        if outside > 0 {
            let reason = format!(
                "{} far from the others",
                counted(i64::try_from(outside).unwrap_or_default(), "value", "values")
            );
            let kept = format!("{column} BETWEEN {} AND {}", general(least, 6), general(most, 6));
            let filter = if stats.nulls > 0 {
                format!("{kept} OR {column} IS NULL")
            } else {
                kept
            };
            found.push(Suggestion::new(
                "Leave out extreme values",
                reason,
                json!({ "filter": filter }),
            ));
        }
    }

    Ok(())
}

fn time(known: &Series, stats: &ColumnStats, found: &mut Vec<Suggestion>) -> PolarsResult<()> {
    let (name, column) = (stats.name.as_str(), identifier(&stats.name));

    if matches!(known.dtype(), DataType::Datetime(..))
        && one(known, |column| {
            column.clone().neq(column.dt().truncate(lit("1d"))).sum()
        })? == 0
    {
        let op = json!({ "cast": Map::from_iter([(name.to_owned(), json!("Date"))]) });
        found.push(Suggestion::new("Change to a date", "Every time is midnight", op));
    }

    if matches!(known.dtype(), DataType::Date | DataType::Datetime(..)) {
        let months = one(known, |column| column.dt().truncate(lit("1mo")).n_unique())?;

        if months > 1 {
            let op = replaced(&format!("{name}_month"), format!("DATE_TRUNC('month', {column})"));
            found.push(Suggestion::new(
                "Take the month",
                format!("The values span {} months", grouped(months)),
                op,
            ));
        }
    }

    Ok(())
}

/// What fits any type: nulls, one value for all rows, and keys that repeat.
fn any(values: &Series, stats: &ColumnStats, found: &mut Vec<Suggestion>) -> PolarsResult<()> {
    let (name, rows) = (stats.name.as_str(), values.len() as u64);

    if rows == 0 {
        return Ok(());
    }

    let drop = json!({ "drop": [name] });

    if stats.nulls == rows {
        found.push(Suggestion::new("Drop the column", "Every value is null", drop));
        return Ok(());
    }

    if stats.distinct == Some(1) && stats.nulls == 0 && rows > 1 {
        found.push(Suggestion::new("Drop the column", "Every row has the same value", drop));
        return Ok(());
    }

    let signed = |count: u64| i64::try_from(count).unwrap_or(i64::MAX);
    let share = format!(
        "Null in {} of {} rows",
        grouped(signed(stats.nulls)),
        grouped(signed(rows))
    );

    if stats.nulls * 10 >= rows * 6 {
        found.push(Suggestion::new("Drop the column", share, drop));
    } else if stats.nulls > 0 {
        found.push(Suggestion::new(
            "Drop the rows with nulls",
            &share,
            json!({ "drop_nulls": [name] }),
        ));
        let fill = match values.dtype() {
            kind if is_number(kind) => Some((json!(0), "0")),
            DataType::String => Some((json!("unknown"), "unknown")),
            DataType::Boolean => Some((json!(false), "false")),
            _ => None,
        };

        if let Some((value, shown)) = fill {
            let op = json!({ "fill_null": { "columns": [name], "value": value } });
            found.push(Suggestion::new(format!("Fill the nulls with {shown}"), share, op));
        }
    }

    if stats.distinct.is_some_and(|distinct| distinct > 0) {
        let repeated = rows - stats.nulls - values.drop_nulls().n_unique()? as u64;

        if repeated > 0 && repeated * 10 <= rows {
            let op = json!({ "unique": { "by": [name], "keep": "first" } });
            let reason = format!("Unique except for {}", counted(signed(repeated), "row", "rows"));
            found.push(Suggestion::new("Keep one row per value", reason, op));
        }
    }

    Ok(())
}
