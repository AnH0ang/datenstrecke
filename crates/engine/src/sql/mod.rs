//! The SQL of Polars, as formulas and queries use it.

mod initcap;

use std::sync::Arc;

use polars::prelude::*;
use polars::sql::SQLContext;

pub use initcap::titled;

/// The expression that a formula describes. It stands alone, so it cannot hold a query of its own. That one would
/// have no tables, and could only read files.
pub fn expression(formula: &str) -> PolarsResult<Expr> {
    let found = polars::sql::sql_expr(initcap::disguised(formula))?;

    if found.into_iter().any(|part| matches!(part, Expr::SubPlan(..))) {
        polars_bail!(SQLInterface: "A formula cannot hold a SELECT");
    }

    initcap::revealed(found)
}

/// The rows that a statement selects from the tables, and from nothing else.
///
/// Polars can also read and write any file that a statement names. The statement comes from a project, and the files
/// would be the ones of the server.
pub fn query<'a>(tables: impl IntoIterator<Item = (&'a str, LazyFrame)>, statement: &str) -> PolarsResult<LazyFrame> {
    let mut context = SQLContext::new()
        .with_function_registry(Arc::new(initcap::Registry))
        .with_file_reads(false)
        .with_file_writes(false);

    for (name, table) in tables {
        context.register(name, table);
    }

    context.execute(statement)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_statement_reaches_no_file() {
        let folder = tempfile::tempdir().unwrap();
        let (secret, target) = (folder.path().join("secret.csv"), folder.path().join("target.csv"));
        std::fs::write(&secret, "word\nhidden\n").unwrap();
        let (secret, target) = (secret.display(), target.display());
        let rows = df!("a" => [1, 2]).unwrap().lazy();

        for statement in [
            format!("SELECT * FROM read_csv('{secret}')"),
            format!("SELECT * FROM '{secret}'"),
            format!("SELECT (SELECT MAX(word) FROM read_csv('{secret}')) AS x FROM self"),
            format!("COPY self TO '{target}'"),
            format!("COPY self FROM '{secret}'"),
        ] {
            let found = query([("self", rows.clone())], &statement).and_then(LazyFrame::collect);

            assert!(found.is_err(), "{statement} gives {found:?}");
        }

        assert!(!folder.path().join("target.csv").exists());
        assert!(expression(&format!("(SELECT MAX(word) FROM read_csv('{secret}'))")).is_err());
    }
}
