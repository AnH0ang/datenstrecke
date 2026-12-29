use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::Step;
use super::kit::{Kit, select};
use crate::Refusal;
use crate::expression::quoted;
use crate::trace::{Rows, text, texts};

/// One row per group.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct GroupBy {
    /// Columns that form a group.
    by: Vec<String>,
    /// Name to aggregate expression.
    #[schemars(extend("minProperties" = 1))]
    agg: IndexMap<String, String>,
}

impl Step for GroupBy {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let keys: Vec<_> = self.by.iter().map(|name| quoted(name)).collect();
        let (mut columns, mut code) = (keys.clone(), Vec::new());

        for (name, sql) in &self.agg {
            let sql = kit.context.render(sql)?;
            code.push(format!("pl.sql_expr({}).alias({})", text(&sql), text(name)));
            columns.push(format!("{sql} AS {}", quoted(name)));
        }

        let groups = if keys.is_empty() {
            String::new()
        } else {
            format!(" GROUP BY {}", keys.join(", "))
        };
        let code = format!("{}.group_by({}).agg({})", rows.code, texts(&self.by), code.join(", "));

        if kit.written {
            return Ok(Rows { code, ..rows });
        }

        Ok(Rows::new(
            select(rows.frame, &format!("SELECT {} FROM self{groups}", columns.join(", ")))?,
            code,
        ))
    }

    fn expressions(&self) -> Vec<(String, String)> {
        self.agg
            .iter()
            .map(|(name, sql)| (format!("agg.{name}"), sql.clone()))
            .collect()
    }
}
