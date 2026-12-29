use std::sync::LazyLock;

use git2::{BranchType, Oid};
use regex::Regex;
use serde::Serialize;

use super::{Commit, MAIN, Repository, failed};
use crate::support::Problem;

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Branch {
    pub name: String,
    pub commit: Commit,
    /// Commits that `main` does not have.
    pub ahead: usize,
    /// Commits of `main` that it does not have.
    pub behind: usize,
}

/// Whether a branch can have this name. `prod` is the environment of `main`.
pub fn check(name: &str) -> laravel::Result<()> {
    static VALID: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$").expect("the pattern is fixed"));
    let odd = ["..", "//", "@{"].iter().any(|part| name.contains(part))
        || [".lock", "/", "."].iter().any(|end| name.ends_with(end))
        || matches!(name, "prod" | "HEAD");

    if odd || !VALID.is_match(name) {
        return Err(Problem::new("branch_name", format!("{name} is not a valid branch name")).into());
    }

    Ok(())
}

impl Repository {
    /// `main` first, and then the ones with the newest commits.
    pub fn branches(&self) -> laravel::Result<Vec<Branch>> {
        let main = self.resolve(MAIN)?.id();
        let mut found = Vec::new();

        for branch in self
            .git
            .branches(Some(BranchType::Local))
            .map_err(|error| failed(&error))?
        {
            let (branch, _) = branch.map_err(|error| failed(&error))?;
            found.extend(self.compare(&branch, main)?);
        }

        found.sort_by_key(|branch| (branch.name != MAIN, std::cmp::Reverse(branch.commit.created_at)));

        Ok(found)
    }

    /// One branch, or nothing when there is none with this name.
    pub fn branch(&self, name: &str) -> laravel::Result<Option<Branch>> {
        let Ok(branch) = self.git.find_branch(name, BranchType::Local) else {
            return Ok(None);
        };

        Ok(self.compare(&branch, self.resolve(MAIN)?.id())?)
    }

    /// How a branch stands to `main`. One whose name is no text cannot be shown.
    fn compare(&self, branch: &git2::Branch<'_>, main: Oid) -> Result<Option<Branch>, Problem> {
        let Ok(name) = branch.name() else { return Ok(None) };
        let commit = branch.get().peel_to_commit().map_err(|error| failed(&error))?;
        let (ahead, behind) = self
            .git
            .graph_ahead_behind(commit.id(), main)
            .map_err(|error| failed(&error))?;

        Ok(Some(Branch {
            name: name.to_owned(),
            commit: Self::describe(&commit),
            ahead,
            behind,
        }))
    }

    pub fn has_branch(&self, name: &str) -> bool {
        self.git.find_branch(name, BranchType::Local).is_ok()
    }

    /// Creates a branch at another one, or at a commit.
    pub fn create_branch(&self, name: &str, start: &str) -> laravel::Result<String> {
        check(name)?;

        if self.has_branch(name) {
            return Err(Problem::conflict("branch_exists", format!("The branch {name} exists already")).into());
        }

        let commit = self.resolve(start)?;
        self.git
            .branch(name, &commit, false)
            .map_err(|error| Problem::new("branch_name", format!("Cannot create {name}: {}", error.message())))?;

        Ok(commit.id().to_string())
    }

    pub fn delete_branch(&self, name: &str) -> laravel::Result<()> {
        let mut branch = self
            .git
            .find_branch(name, BranchType::Local)
            .map_err(|_| Problem::missing("unknown_ref", format!("No branch {name}")))?;

        Ok(branch.delete().map_err(|error| failed(&error))?)
    }
}
