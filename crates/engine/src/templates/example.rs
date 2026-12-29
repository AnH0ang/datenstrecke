use std::path::Path;
use std::sync::LazyLock;

use regex::{Captures, NoExpand, Regex};

use crate::Refusal;
use crate::flow::{Files, MANIFEST};
use crate::formatting;

/// Which Python packages a project uses, and in which versions.
const DEPENDENCIES: [&str; 2] = ["pyproject.toml", "uv.lock"];

/// A folder in `examples`. Its name is also the name of the project in it.
pub struct Example {
    pub name: &'static str,
    /// Paths and texts.
    pub files: &'static [(&'static str, &'static str)],
}

/// Puts the files of an example into the program.
macro_rules! example {
    ($name:literal: $($path:literal)+) => {
        $crate::templates::Example {
            name: $name,
            files: &[$((
                $path,
                include_str!(concat!("../../../../examples/", $name, "/", $path)),
            )),+],
        }
    };
}

pub(super) use example;

impl Example {
    /// The files under the name of a new project.
    pub fn files(&self, name: &str, source: Option<&Path>) -> Files {
        let named = |path: &str, text: &str| match path {
            MANIFEST => text.replacen(&format!("project: {}", self.name), &format!("project: {name}"), 1),
            path if DEPENDENCIES.contains(&path) => {
                let text = text.replace(&format!("name = \"{}\"", self.name), &format!("name = \"{name}\""));

                match source {
                    Some(source) => sourced(&text, source),
                    // The lockfile stays as it is: uv corrects the entry of datenstrecke and keeps every other version.
                    None if path == "pyproject.toml" => released(&text),
                    None => text,
                }
            }
            _ => text.to_owned(),
        };

        self.files
            .iter()
            .map(|(path, text)| ((*path).to_owned(), named(path, text)))
            .collect()
    }
}

/// Takes datenstrecke from a folder, in the place of the repository that the example lies in.
fn sourced(text: &str, source: &Path) -> String {
    static ABOVE: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r#"(path|editable) = "\.\./\.\.[^"]*""#).expect("the pattern is fixed"));

    ABOVE
        .replace_all(text, |found: &Captures<'_>| {
            format!("{} = \"{}\"", &found[1], source.display())
        })
        .into_owned()
}

/// Takes datenstrecke from `PyPI`, in this version or a newer one.
fn released(pyproject: &str) -> String {
    static SOURCES: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"\n\[tool\.uv\.sources\]\ndatenstrecke = .*\n").expect("the pattern is fixed"));
    static REQUIRED: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r#""(datenstrecke\[.+?\])""#).expect("the pattern is fixed"));

    let text = SOURCES.replace(pyproject, "");
    let required = concat!("\"$1>=", env!("CARGO_PKG_VERSION"), "\"");

    REQUIRED.replace_all(&text, required).into_owned()
}

/// A manifest with another description.
pub fn described(manifest: &str, description: &str) -> Result<String, Refusal> {
    static LINE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?m)^description:.*$").expect("the pattern is fixed"));

    // Every text in JSON is one in YAML.
    let line = format!("description: {}", serde_json::Value::from(description));

    formatting::format(&LINE.replace(manifest, NoExpand(&line)))
}
