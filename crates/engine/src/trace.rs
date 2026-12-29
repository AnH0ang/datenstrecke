//! Polars plans that know their own source, so that what runs and what is exported as code cannot differ.

use polars::prelude::*;

use crate::{Refusal, sql};

/// A lazy frame, and the Python that gives the same one.
#[derive(Clone)]
pub struct Rows {
    pub frame: LazyFrame,
    pub code: String,
}

/// An expression, and the Python that gives the same one.
#[derive(Clone)]
pub struct Term {
    pub expr: Expr,
    pub code: String,
}

impl Rows {
    pub fn new(frame: LazyFrame, code: impl Into<String>) -> Self {
        Self {
            frame,
            code: code.into(),
        }
    }

    /// A call of a method, with its arguments as they are written in Python.
    #[must_use]
    pub fn call(self, method: &str, arguments: &str, apply: impl FnOnce(LazyFrame) -> LazyFrame) -> Self {
        Self {
            frame: apply(self.frame),
            code: format!("{}.{method}({arguments})", self.code),
        }
    }

    #[must_use]
    pub fn with_columns(self, terms: &[Term]) -> Self {
        let exprs: Vec<_> = terms.iter().map(|term| term.expr.clone()).collect();

        self.call("with_columns", &listed(terms), |frame| frame.with_columns(exprs))
    }

    #[must_use]
    pub fn filter(self, term: Term) -> Self {
        self.call("filter", &term.code, |frame| frame.filter(term.expr))
    }
}

impl Term {
    pub fn new(expr: Expr, code: impl Into<String>) -> Self {
        Self {
            expr,
            code: code.into(),
        }
    }

    pub fn column(name: &str) -> Self {
        Self::new(col(name), format!("pl.col({})", text(name)))
    }

    pub fn sql(expression: &str) -> Result<Self, Refusal> {
        Ok(Self::new(
            sql::expression(expression)?,
            format!("pl.sql_expr({})", text(expression)),
        ))
    }

    #[must_use]
    pub fn call(self, method: &str, arguments: &str, apply: impl FnOnce(Expr) -> Expr) -> Self {
        Self {
            expr: apply(self.expr),
            code: format!("{}.{method}({arguments})", self.code),
        }
    }

    #[must_use]
    pub fn alias(self, name: &str) -> Self {
        self.call("alias", &text(name), |expr| expr.alias(name))
    }

    /// Two terms with an operator between them.
    #[must_use]
    pub fn combine(self, operator: &str, other: Self, apply: impl FnOnce(Expr, Expr) -> Expr) -> Self {
        Self {
            expr: apply(self.expr, other.expr),
            code: format!("({} {operator} {})", self.code, other.code),
        }
    }
}

fn listed(terms: &[Term]) -> String {
    match terms {
        [only] => only.code.clone(),
        _ => format!(
            "[{}]",
            terms
                .iter()
                .map(|term| term.code.as_str())
                .collect::<Vec<_>>()
                .join(", ")
        ),
    }
}

/// A text as Python writes it.
pub fn text(value: &str) -> String {
    let quote = if value.contains('\'') && !value.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut written = String::from(quote);

    for part in value.chars() {
        match part {
            '\\' => written.push_str("\\\\"),
            '\n' => written.push_str("\\n"),
            '\r' => written.push_str("\\r"),
            '\t' => written.push_str("\\t"),
            part if part == quote => written.extend(['\\', part]),
            part => written.push(part),
        }
    }

    written.push(quote);
    written
}

pub fn texts<T: AsRef<str>>(values: &[T]) -> String {
    format!(
        "[{}]",
        values
            .iter()
            .map(|value| text(value.as_ref()))
            .collect::<Vec<_>>()
            .join(", ")
    )
}

pub const fn truth(value: bool) -> &'static str {
    if value { "True" } else { "False" }
}
