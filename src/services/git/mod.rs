//! Bare repositories, one for each project. Nothing else in the server touches git.
//!
//! These calls wait for the disk, so a handler makes them inside of [`super::blocking`].

mod branches;
mod checkout;
mod commits;
mod files;
mod merges;
mod remotes;

use std::path::PathBuf;

use git2::{Commit as GitCommit, Oid, Signature};
use laravel::time::Timestamp;
use serde::Serialize;

pub use branches::Branch;
pub use commits::Changes;
pub use files::File;
pub use merges::{Conflicts, Merged};
pub use remotes::{check as check_remote, same_host};

use crate::config::Paths;
use crate::models::User;
use crate::support::Problem;

/// The branch that `prod` follows, whatever a remote calls its default.
pub const MAIN: &str = "main";

pub struct Repository {
    slug: String,
    git: git2::Repository,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Commit {
    pub id: String,
    pub message: String,
    pub author: String,
    pub email: String,
    pub created_at: Timestamp,
    pub parents: Vec<String>,
}

/// Who a commit is by.
#[derive(Clone, Debug)]
pub struct Author {
    pub name: String,
    pub email: String,
}

impl From<&User> for Author {
    fn from(user: &User) -> Self {
        Self {
            name: user.name.clone(),
            email: user.email.clone().unwrap_or_default(),
        }
    }
}

impl Author {
    fn signature(&self) -> Result<Signature<'static>, git2::Error> {
        let or = |text: &str, other: &str| {
            if text.is_empty() {
                other.to_owned()
            } else {
                text.to_owned()
            }
        };

        Signature::now(
            &or(&or(&self.name, &self.email), "datenstrecke"),
            &or(&self.email, "datenstrecke@localhost"),
        )
    }
}

fn folder() -> PathBuf {
    laravel::config().section::<Paths>().repositories.clone()
}

fn path_of(slug: &str) -> PathBuf {
    folder().join(format!("{slug}.git"))
}

/// An error of git that nobody could foresee, such as a broken file.
fn failed(error: &git2::Error) -> Problem {
    Problem::new("git", error.message().to_owned())
}

impl Repository {
    pub fn open(slug: &str) -> laravel::Result<Self> {
        let git = git2::Repository::open_bare(path_of(slug)).map_err(|error| failed(&error))?;

        Ok(Self {
            slug: slug.to_owned(),
            git,
        })
    }

    pub fn create(slug: &str) -> laravel::Result<Self> {
        std::fs::create_dir_all(folder())?;
        let mut options = git2::RepositoryInitOptions::new();
        options.bare(true).initial_head(MAIN).map_err(|error| failed(&error))?;
        let git = git2::Repository::init_opts(path_of(slug), &options).map_err(|error| failed(&error))?;

        Ok(Self {
            slug: slug.to_owned(),
            git,
        })
    }

    /// Deletes the repository with all of its checkouts.
    /// Gives a repository another name, if there is one.
    pub fn rename(slug: &str, other: &str) -> laravel::Result<()> {
        if path_of(slug).exists() {
            tracing::warn!("the repository {slug} belongs to no project, and is now {other}");
            std::fs::rename(path_of(slug), path_of(other))?;
        }

        Ok(())
    }

    pub fn delete(slug: &str) -> laravel::Result<()> {
        for folder in [path_of(slug), folder().join("checkouts").join(slug)] {
            if folder.exists() {
                std::fs::remove_dir_all(folder)?;
            }
        }

        Ok(())
    }

    /// A branch, or a commit by its id.
    fn resolve(&self, reference: &str) -> Result<GitCommit<'_>, Problem> {
        let branch = self.git.find_branch(reference, git2::BranchType::Local).ok();
        let found = match branch {
            Some(branch) => branch.get().peel_to_commit(),
            None => self
                .git
                .revparse_single(reference)
                .and_then(|object| object.peel_to_commit()),
        };

        found.map_err(|_| Problem::new("unknown_ref", format!("No branch or commit {reference}")))
    }

    /// The whole id of what a branch or the start of an id stands for.
    pub fn commit_id(&self, reference: &str) -> laravel::Result<String> {
        Ok(self.resolve(reference)?.id().to_string())
    }

    /// Moves a branch only if nobody else has moved it meanwhile.
    fn move_branch(&self, branch: &str, to: Oid, before: Option<Oid>) -> laravel::Result<()> {
        let name = format!("refs/heads/{branch}");
        let stale = || Problem::conflict("stale_branch", "The branch has a newer commit. Load it and try again");
        let moved = match before {
            // Git compares and moves under one lock.
            Some(before) => self.git.reference_matching(&name, to, true, before, "datenstrecke"),
            None => self.git.reference(&name, to, false, "datenstrecke"),
        };

        match moved {
            Ok(_) => Ok(()),
            Err(error) if matches!(error.code(), git2::ErrorCode::Modified | git2::ErrorCode::Exists) => {
                Err(stale().into())
            }
            Err(error) => Err(failed(&error).into()),
        }
    }

    fn describe(commit: &GitCommit<'_>) -> Commit {
        let author = commit.author();

        Commit {
            id: commit.id().to_string(),
            message: String::from_utf8_lossy(commit.message_bytes()).trim().to_owned(),
            author: String::from_utf8_lossy(author.name_bytes()).into_owned(),
            email: String::from_utf8_lossy(author.email_bytes()).into_owned(),
            created_at: Timestamp::from_second(commit.time().seconds()).unwrap_or(Timestamp::UNIX_EPOCH),
            parents: commit.parent_ids().map(|parent| parent.to_string()).collect(),
        }
    }
}
