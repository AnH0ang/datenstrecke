use std::collections::{BTreeMap, BTreeSet};

use datenstrecke_engine::flow::Files;
use datenstrecke_engine::project::{Project as Definition, Section};
use laravel::db::Builder;
use laravel::time::Timestamp;
use serde::Serialize;
use serde_json::{Value, json};

use super::{Role, holds};
use crate::models::{MergeRequest, MergeRequestStatus, Project};
use crate::services::git::{Conflicts, MAIN, Repository};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// What a branch brings to `main`.
#[derive(Debug, Serialize)]
pub struct Change {
    branch: String,
    /// The commit that both have in common.
    base: String,
    head: String,
    ahead: usize,
    behind: usize,
    files: Vec<FileChange>,
    nodes: Vec<NodeChange>,
    /// What cannot be merged without a person, with markers in the text.
    conflicts: Conflicts,
    request: Option<Request>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
enum Status {
    Added,
    Changed,
    Removed,
}

#[derive(Debug, Serialize)]
struct FileChange {
    path: String,
    status: Status,
    before: Option<String>,
    after: Option<String>,
}

#[derive(Debug, PartialEq, Eq, Serialize)]
struct NodeChange {
    node: String,
    role: Role,
    flow: String,
    /// The type of a transform, or what a dataset holds. A broken transform has none.
    #[serde(rename = "type")]
    kind: String,
    status: Status,
}

/// The open merge request of the branch.
#[derive(Debug, Serialize)]
struct Request {
    title: String,
    description: String,
    author: String,
    created_at: Timestamp,
}

impl MergeRequest {
    /// The open one of a branch. There is at most one.
    pub fn open_for(project: &Project, branch: &str) -> Builder<Self> {
        Self::query().filter(
            Self::project_id.eq(project.id) & Self::branch.eq(branch) & Self::status.eq(MergeRequestStatus::Open),
        )
    }
}

impl Project {
    pub async fn change(&self, branch: String) -> laravel::Result<Change> {
        let request = MergeRequest::open_for(self, &branch)
            .with(MergeRequest::author)
            .first()
            .await?;
        let request = request.map(|request| Request {
            author: request.author.label().to_owned(),
            title: request.title,
            description: request.description,
            created_at: request.created_at,
        });
        let slug = self.slug.clone();
        let change = blocking(move || compared(&slug, branch)).await?;

        Ok(Change { request, ..change })
    }
}

fn compared(slug: &str, branch: String) -> laravel::Result<Change> {
    let repository = Repository::open(slug)?;
    let found = repository
        .branch(&branch)?
        .ok_or_else(|| Problem::new("unknown_ref", format!("No branch {branch}")))?;
    let (base, head) = (repository.merge_base(MAIN, &branch)?, found.commit.id);
    let (before, after) = (engine::project(slug, &base)?, engine::project(slug, &head)?);

    Ok(Change {
        ahead: found.ahead,
        behind: found.behind,
        files: files(&before.files, &after.files),
        nodes: nodes(&before, &after),
        conflicts: if found.behind > 0 {
            repository.merge_preview(MAIN, &branch)?
        } else {
            Conflicts::new()
        },
        request: None,
        branch,
        base,
        head,
    })
}

fn status(before: bool, after: bool) -> Status {
    match (before, after) {
        (false, _) => Status::Added,
        (_, false) => Status::Removed,
        _ => Status::Changed,
    }
}

fn files(before: &Files, after: &Files) -> Vec<FileChange> {
    let paths: BTreeMap<_, _> = before.iter().chain(after).collect();

    paths
        .into_keys()
        .map(|path| (path, before.get(path), after.get(path)))
        .filter(|(_, old, new)| old != new)
        .map(|(path, old, new)| FileChange {
            path: path.clone(),
            status: status(old.is_some(), new.is_some()),
            before: old.cloned(),
            after: new.cloned(),
        })
        .collect()
}

/// The datasets and transforms that differ between two versions of a project.
fn nodes(before: &Definition, after: &Definition) -> Vec<NodeChange> {
    let names: BTreeSet<_> = [before, after]
        .into_iter()
        .flat_map(|side| {
            side.datasets()
                .keys()
                .chain(side.transforms().keys())
                .chain(side.entries.keys())
        })
        .collect();

    names
        .into_iter()
        .map(|name| (name, shape(before, name), shape(after, name)))
        .filter(|(_, old, new)| old != new)
        .map(|(name, old, new)| {
            let side = if new.is_some() { after } else { before };
            let (role, kind) = role(side, name);

            NodeChange {
                node: name.clone(),
                role,
                flow: side.file_of(name).to_owned(),
                kind,
                status: status(old.is_some(), new.is_some()),
            }
        })
        .collect()
}

/// Everything that makes a node what it is. Nothing when there is none with this name, and something for a broken one.
fn shape(side: &Definition, name: &str) -> Option<Value> {
    let (dataset, transform) = (side.datasets().get(name), side.transforms().get(name));

    if dataset.is_none() && transform.is_none() && !side.entries.contains_key(name) {
        return None;
    }

    Some(json!([transform, dataset, side.file_of(name)]))
}

fn role(side: &Definition, name: &str) -> (Role, String) {
    let is_transform = side
        .entries
        .get(name)
        .is_some_and(|entry| entry.section == Section::Transforms);

    if is_transform {
        let kind = side.transforms().get(name).map(|transform| transform.tag().to_owned());

        return (Role::Transform, kind.unwrap_or_default());
    }

    (Role::Dataset, holds(side.holds(name)))
}
