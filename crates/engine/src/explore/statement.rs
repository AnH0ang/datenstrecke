use std::collections::HashSet;
use std::sync::LazyLock;

use polars::prelude::LazyFrame;
use regex::Regex;

use crate::flow::Holds;
use crate::workspace::Workspace;
use crate::{Refusal, sql};

static SELECT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:\s*--[^\n]*\n)*[\s(]*(?:SELECT|WITH|FROM)\b").expect("the pattern is written in this file")
});
static WORD: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\w+").expect("the pattern is written in this file"));

/// One `SELECT` over the datasets that it names, and over nothing else.
pub fn run(workspace: &Workspace, query: &str) -> Result<LazyFrame, Refusal> {
    let text = workspace
        .context
        .render(&query.replace("\r\n", "\n").replace('\r', "\n"))?;

    if !SELECT.is_match(&text) {
        return Err(Refusal::new(
            "Only a query that starts with SELECT or WITH can run here",
        ));
    }

    let names = tables_named(workspace, &text);
    let tables = names
        .iter()
        .map(|name| Ok((name.as_str(), workspace.frame(name)?)))
        .collect::<Result<Vec<_>, Refusal>>()?;

    Ok(sql::query(tables, &text)?)
}

/// The datasets whose name stands in a query.
pub fn tables_named(workspace: &Workspace, query: &str) -> Vec<String> {
    let words: HashSet<_> = WORD.find_iter(query).map(|word| word.as_str()).collect();
    let project = &workspace.project;

    project
        .datasets()
        .keys()
        .filter(|name| words.contains(name.as_str()) && project.holds(name) == Holds::Table)
        .cloned()
        .collect()
}
