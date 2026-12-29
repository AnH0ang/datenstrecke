use std::collections::BTreeMap;

use git2::{Index, IndexConflict, MergeFileOptions, Oid};

use super::{Author, Repository, failed};
use crate::support::Problem;

/// Paths to the texts with conflict markers. A file that one side deleted has an empty one.
pub type Conflicts = BTreeMap<String, String>;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Merged {
    Done(String),
    /// Nothing was written.
    Conflicting(Conflicts),
}

impl Repository {
    pub fn merge_base(&self, one: &str, other: &str) -> laravel::Result<String> {
        let (one_id, other_id) = (self.resolve(one)?.id(), self.resolve(other)?.id());
        let base = self
            .git
            .merge_base(one_id, other_id)
            .map_err(|_| Problem::new("unrelated", format!("{one} and {other} have no common history")))?;

        Ok(base.to_string())
    }

    /// A three-way merge of one file. The second value says whether conflict markers remain.
    pub fn merge_texts(
        &self,
        base: Option<&str>,
        ours: &str,
        theirs: &str,
        path: &str,
    ) -> laravel::Result<(String, bool)> {
        let ancestor = match base {
            Some(base) => {
                let id = Oid::from_str(base).map_err(|_| Problem::new("unknown_file", format!("No version {base}")))?;
                let mut entry = self.entry(path, "")?;
                entry.id = id;
                entry
            }
            None => self.entry(path, "")?,
        };
        let merged = self
            .git
            .merge_file_from_index(
                &ancestor,
                &self.entry(path, ours)?,
                &self.entry(path, theirs)?,
                Some(&mut options()?),
            )
            .map_err(|error| failed(&error))?;

        Ok((
            String::from_utf8_lossy(merged.content()).into_owned(),
            !merged.is_automergeable(),
        ))
    }

    fn conflicts(&self, index: &Index) -> Result<Conflicts, Problem> {
        let mut found = Conflicts::new();

        for conflict in index.conflicts().map_err(|error| failed(&error))? {
            let IndexConflict { ancestor, our, their } = conflict.map_err(|error| failed(&error))?;
            let Some(entry) = our.as_ref().or(their.as_ref()).or(ancestor.as_ref()) else {
                continue;
            };
            let path = String::from_utf8_lossy(&entry.path).into_owned();
            let text = match (&our, &their) {
                (Some(our), Some(their)) => {
                    let empty;
                    let ancestor = if let Some(ancestor) = &ancestor {
                        ancestor
                    } else {
                        empty = self.entry(&path, "")?;
                        &empty
                    };
                    let merged = self
                        .git
                        .merge_file_from_index(ancestor, our, their, Some(&mut options()?));

                    String::from_utf8_lossy(merged.map_err(|error| failed(&error))?.content()).into_owned()
                }
                _ => String::new(),
            };
            found.insert(path, text);
        }

        Ok(found)
    }

    /// The conflicts that a merge would leave.
    pub fn merge_preview(&self, source: &str, target: &str) -> laravel::Result<Conflicts> {
        let (into, other) = (self.resolve(target)?, self.resolve(source)?);
        let index = self
            .git
            .merge_commits(&into, &other, None)
            .map_err(|error| failed(&error))?;

        Ok(self.conflicts(&index)?)
    }

    /// Merges one branch into another. `resolutions` are the texts that somebody chose for files with conflicts.
    pub fn merge(
        &self,
        source: &str,
        target: &str,
        message: &str,
        author: &Author,
        resolutions: &BTreeMap<String, String>,
    ) -> laravel::Result<Merged> {
        let (into, other) = (self.resolve(target)?, self.resolve(source)?);

        if self
            .git
            .merge_base(into.id(), other.id())
            .is_ok_and(|base| base == other.id())
        {
            return Ok(Merged::Done(into.id().to_string()));
        }

        let mut index = self
            .git
            .merge_commits(&into, &other, None)
            .map_err(|error| failed(&error))?;
        let mut conflicts = self.conflicts(&index)?;

        for (path, text) in resolutions {
            if conflicts.remove(path).is_some() {
                let resolved = |index: &mut Index, entry| {
                    index.conflict_remove(std::path::Path::new(path))?;
                    index.add(&entry)
                };
                resolved(&mut index, self.entry(path, text)?).map_err(|error| failed(&error))?;
            }
        }

        if !conflicts.is_empty() {
            return Ok(Merged::Conflicting(conflicts));
        }

        let tree = index.write_tree_to(&self.git).map_err(|error| failed(&error))?;
        let before = into.id();
        let id = self.create_commit(tree, message, author, &[into, other])?;
        self.move_branch(target, id, Some(before))?;

        Ok(Merged::Done(id.to_string()))
    }
}

fn options() -> Result<MergeFileOptions, Problem> {
    let mut options = MergeFileOptions::new();
    options
        .our_label("ours")
        .and_then(|options| options.their_label("theirs"))
        .map_err(|error| failed(&error))?;

    Ok(options)
}
