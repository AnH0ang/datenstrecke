//! Which code a step depends on.

use std::collections::BTreeMap;

use ruff_python_ast::Stmt;
use ruff_python_ast::token::TokenKind;
use ruff_python_ast::visitor::source_order::{SourceOrderVisitor, walk_stmt};
use ruff_python_parser::parse_module;
use ruff_text_size::Ranged;

use super::functions::{INLINE, is_python, module_name};
use crate::flow::Files;
use crate::hashing::digest;

/// A hash over the code of a step and of every module of the project that it imports. Comments and blank lines do not
/// count. It is empty for what runs no code.
pub fn code_hash(files: &Files, script: Option<&str>, functions: &[&str]) -> String {
    if script.is_none() && functions.is_empty() {
        return String::new();
    }

    let mut modules: BTreeMap<String, &str> = files
        .iter()
        .filter(|(path, _)| is_python(path))
        .map(|(path, text)| (module_name(path), text.as_str()))
        .collect();
    let mut pending: Vec<String> = functions
        .iter()
        .map(|reference| reference.split(':').next().unwrap_or_default().to_owned())
        .collect();

    if let Some(script) = script {
        modules.insert(INLINE.to_owned(), script);
        pending.push(INLINE.to_owned());
    }

    let mut seen = BTreeMap::new();

    while let Some(name) = pending.pop() {
        let Some(text) = modules.get(&name).filter(|_| !seen.contains_key(&name)) else {
            continue;
        };
        let (code, imports) = code_of(&name, text);
        seen.insert(name, code);
        pending.extend(imports);
    }

    digest(&format!("{seen:?}"), 8)
}

/// The tokens of a module that mean something, and the modules that it may import.
fn code_of(name: &str, text: &str) -> (String, Vec<String>) {
    let Ok(parsed) = parse_module(text) else {
        return (text.to_owned(), Vec::new());
    };
    let mut code = String::with_capacity(text.len());

    for token in parsed.tokens() {
        match token.kind() {
            TokenKind::Comment | TokenKind::NonLogicalNewline => {}
            TokenKind::Indent => code.push('\u{1}'),
            TokenKind::Dedent => code.push('\u{2}'),
            TokenKind::Newline => code.push('\n'),
            _ => {
                code.push_str(&text[token.range()]);
                code.push(' ');
            }
        }
    }

    let mut imports = Imports {
        module: name,
        found: Vec::new(),
    };
    imports.visit_body(&parsed.syntax().body);

    (code, imports.found)
}

struct Imports<'a> {
    module: &'a str,
    found: Vec<String>,
}

impl<'ast> SourceOrderVisitor<'ast> for Imports<'_> {
    fn visit_stmt(&mut self, statement: &'ast Stmt) {
        match statement {
            Stmt::Import(import) => self
                .found
                .extend(import.names.iter().map(|alias| alias.name.to_string())),
            Stmt::ImportFrom(import) => {
                let parents: Vec<_> = self.module.split('.').collect();
                let level = import.level as usize;
                let kept = if level > 0 {
                    parents.len().saturating_sub(level)
                } else {
                    0
                };
                let base: Vec<_> = parents[..kept]
                    .iter()
                    .copied()
                    .chain(import.module.as_ref().map(ruff_python_ast::Identifier::as_str))
                    .collect();
                let base = base.join(".");
                self.found
                    .extend(import.names.iter().map(|alias| format!("{base}.{}", alias.name)));
                self.found.push(base);
            }
            _ => walk_stmt(self, statement),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn files(helper: &str) -> Files {
        Files::from([
            (
                "steps/main.py".to_owned(),
                "from .helper import double\n\ndef run():\n    return double(1)\n".to_owned(),
            ),
            ("steps/helper.py".to_owned(), helper.to_owned()),
            ("steps/other.py".to_owned(), "x = 1\n".to_owned()),
        ])
    }

    #[test]
    fn a_hash_changes_with_the_code_that_is_used_and_not_with_its_comments() {
        let hash = |files: &Files| code_hash(files, None, &["steps.main:run"]);
        let before = hash(&files("def double(x):\n    return x * 2\n"));

        assert_eq!(
            hash(&files("# Twice as much\ndef double(x):\n\n    return x * 2  # fast\n")),
            before
        );
        assert_ne!(hash(&files("def double(x):\n    return x * 3\n")), before);

        let mut others = files("def double(x):\n    return x * 2\n");
        others.insert("steps/other.py".into(), "x = 2\n".into());
        assert_eq!(hash(&others), before);
    }

    #[test]
    fn code_in_a_flow_counts_with_what_it_imports() {
        let script = Some("from steps.helper import double\n");
        let before = code_hash(&files("def double(x):\n    return x * 2\n"), script, &[]);

        assert_ne!(
            code_hash(&files("def double(x):\n    return x * 3\n"), script, &[]),
            before
        );
        assert_eq!(code_hash(&files(""), None, &[]), "");
    }
}
