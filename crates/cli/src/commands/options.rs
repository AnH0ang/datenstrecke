use std::path::{Path, PathBuf};
use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::flow::MANIFEST;
use datenstrecke_engine::local::LocalProject;
use datenstrecke_engine::workspace::Workspace;
use indexmap::IndexMap;
use serde_json::{Value, json};

use crate::python;

/// Which project, and under which circumstances.
#[derive(Args)]
pub struct Options {
    /// `prod`, or the name of a branch
    #[arg(long, default_value = "dev")]
    env: String,
    /// `name=value`, may be repeated
    #[arg(long, value_parser = pair)]
    param: Vec<(String, String)>,
    /// Logical date of the run, as 2026-12-26
    #[arg(long)]
    date: Option<jiff::civil::Date>,
    /// The project folder
    #[arg(long, short = 'C', default_value = ".")]
    project: PathBuf,
}

fn pair(text: &str) -> Result<(String, String), String> {
    let (name, value) = text
        .split_once('=')
        .ok_or_else(|| format!("takes name=value, not {text}"))?;

    Ok((name.to_owned(), value.to_owned()))
}

/// The name of a project on a server.
pub fn project_key(folder: &Path) -> Result<String, Refusal> {
    let project = LocalProject::open(folder, "dev")?.load()?;

    project
        .manifest
        .map(|manifest| manifest.project)
        .ok_or_else(|| Refusal::new(format!("{MANIFEST} is not valid")))
}

impl Options {
    /// What a build on the server has to know.
    pub fn build(&self, targets: &[String], force: bool) -> (&str, Value) {
        let params: serde_json::Map<_, _> = self
            .param
            .iter()
            .map(|(name, value)| (name.clone(), value.clone().into()))
            .collect();

        (
            &self.env,
            json!({ "targets": targets, "force": force, "params": params, "run_date": self.date }),
        )
    }

    pub fn local(&self) -> Result<LocalProject, Refusal> {
        LocalProject::open(&self.project, &self.env)
    }

    pub fn workspace(&self) -> Result<Workspace, Refusal> {
        let date = self.date.unwrap_or_else(|| jiff::ZonedDateTime::now().date());
        let params: IndexMap<_, _> = self
            .param
            .iter()
            .map(|(name, value)| (name.clone(), Value::String(value.clone())))
            .collect();

        let local = self.local()?;
        let python = python::host(&local)?;

        local.workspace(&date.to_string(), &params, python)
    }

    /// A project whose files are right. Prints what is wrong otherwise.
    pub fn valid(&self) -> Result<Result<Workspace, ExitCode>, Refusal> {
        let workspace = self.workspace()?;
        let mut errors = workspace.project.errors().peekable();

        if errors.peek().is_none() {
            drop(errors);
            return Ok(Ok(workspace));
        }

        for error in errors {
            eprintln!("{error}");
        }

        Ok(Err(ExitCode::from(2)))
    }
}
