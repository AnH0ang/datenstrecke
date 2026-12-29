use std::collections::BTreeMap;
use std::path::Path;

use git2::{ErrorCode, Index, IndexEntry, IndexTime, Oid, RevertOptions, Sort};

use super::{Author, Commit, Repository, failed};
use crate::support::Problem;

/// Paths to their new texts. `None` deletes a file.
pub type Changes = BTreeMap<String, Option<String>>;

impl Repository {
    pub fn commit(&self, reference: &str) -> laravel::Result<Commit> {
        Ok(Self::describe(&self.resolve(reference)?))
    }

    /// The newest commits first.
    pub fn history(&self, reference: &str, limit: usize) -> laravel::Result<Vec<Commit>> {
        let mut walk = self.git.revwalk().map_err(|error| failed(&error))?;
        walk.set_sorting(Sort::TOPOLOGICAL | Sort::TIME)
            .map_err(|error| failed(&error))?;
        walk.push(self.resolve(reference)?.id())
            .map_err(|error| failed(&error))?;
        let mut found = Vec::new();

        for id in walk.take(limit) {
            let commit = id
                .and_then(|id| self.git.find_commit(id))
                .map_err(|error| failed(&error))?;
            found.push(Self::describe(&commit));
        }

        Ok(found)
    }

    pub(super) fn entry(&self, path: &str, text: &str) -> Result<IndexEntry, Problem> {
        let id = self.git.blob(text.as_bytes()).map_err(|error| failed(&error))?;

        Ok(IndexEntry {
            ctime: IndexTime::new(0, 0),
            mtime: IndexTime::new(0, 0),
            dev: 0,
            ino: 0,
            mode: 0o100_644,
            uid: 0,
            gid: 0,
            file_size: 0,
            id,
            flags: 0,
            flags_extended: 0,
            path: path.as_bytes().to_vec(),
        })
    }

    /// Commits texts to a branch. Returns `None` when nothing changes.
    ///
    /// `since` is the commit that the changes were made on. When it is no longer the newest one, nothing is written.
    pub fn write(
        &self,
        branch: &str,
        changes: &Changes,
        message: &str,
        author: &Author,
        since: Option<&str>,
    ) -> laravel::Result<Option<String>> {
        // The first commit of a repository has nothing before it. `is_empty` of git cannot tell, because it asks the
        // settings of the machine what the first branch is called.
        let parent = match self.git.head() {
            Err(error) if error.code() == ErrorCode::UnbornBranch => None,
            _ => Some(self.resolve(branch)?),
        };

        if let (Some(parent), Some(since)) = (&parent, since)
            && parent.id().to_string() != since
        {
            return Err(
                Problem::conflict("stale_branch", "The branch has a newer commit. Load it and try again").into(),
            );
        }

        let mut index = Index::new().map_err(|error| failed(&error))?;

        if let Some(parent) = &parent {
            index
                .read_tree(&parent.tree().map_err(|error| failed(&error))?)
                .map_err(|error| failed(&error))?;
        }

        for (path, text) in changes {
            match text {
                Some(text) => index.add(&self.entry(path, text)?),
                None => index.remove(Path::new(path), 0),
            }
            .map_err(|error| Problem::new("file_path", format!("{path}: {}", error.message())))?;
        }

        let tree = index.write_tree_to(&self.git).map_err(|error| failed(&error))?;

        if parent.as_ref().is_some_and(|parent| parent.tree_id() == tree) {
            return Ok(None);
        }

        let before = parent.as_ref().map(git2::Commit::id);
        let id = self.create_commit(tree, message, author, parent.as_slice())?;
        self.move_branch(branch, id, before)?;

        Ok(Some(id.to_string()))
    }

    pub(super) fn create_commit(
        &self,
        tree: Oid,
        message: &str,
        author: &Author,
        parents: &[git2::Commit<'_>],
    ) -> Result<Oid, Problem> {
        let written = || {
            let (who, tree) = (author.signature()?, self.git.find_tree(tree)?);

            self.git
                .commit(None, &who, &who, message, &tree, &parents.iter().collect::<Vec<_>>())
        };

        written().map_err(|error| failed(&error))
    }

    /// Takes back what one commit changed, as a new commit.
    pub fn revert(&self, branch: &str, commit: &str, author: &Author) -> laravel::Result<String> {
        let (head, wrong) = (self.resolve(branch)?, self.resolve(commit)?);
        let mut options = RevertOptions::new();

        if wrong.parent_count() == 0 {
            let message = "The first commit cannot be reverted, because nothing came before it";

            return Err(Problem::new("first_commit", message).into());
        }

        // Of a merge, what came from the branch is taken back.
        let mainline = u32::from(wrong.parent_count() > 1);
        options.mainline(mainline);
        let mut index = self
            .git
            .revert_commit(&wrong, &head, mainline, None)
            .map_err(|error| failed(&error))?;

        if index.has_conflicts() {
            let message = "Later commits changed the same lines. Edit the files instead";

            return Err(Problem::conflict("conflict", message).into());
        }

        let tree = index.write_tree_to(&self.git).map_err(|error| failed(&error))?;

        if tree == head.tree_id() {
            return Err(Problem::new("nothing_to_do", "Nothing is left to revert").into());
        }

        let described = Self::describe(&wrong);
        let title = described.message.lines().next().unwrap_or_default();
        let id = self.create_commit(tree, &format!("Revert “{title}”"), author, std::slice::from_ref(&head))?;
        self.move_branch(branch, id, Some(head.id()))?;

        Ok(id.to_string())
    }

    /// The files that a commit changed, with the text they had before it. A file that it added had none.
    pub fn undone(&self, commit: &str) -> laravel::Result<Changes> {
        let found = self.resolve(commit)?;
        let Ok(parent) = found.parent(0) else {
            return Ok(self.files(commit)?.into_iter().map(|file| (file.path, None)).collect());
        };
        let before = self.texts(&parent.id().to_string())?;
        let changed = || {
            let (old, new) = (parent.tree()?, found.tree()?);

            self.git.diff_tree_to_tree(Some(&old), Some(&new), None)
        };
        let changed = changed().map_err(|error| failed(&error))?;
        let paths = changed
            .deltas()
            .flat_map(|delta| [delta.old_file(), delta.new_file()].map(|file| file.path().map(Path::to_path_buf)));

        Ok(paths
            .flatten()
            .map(|path| path.to_string_lossy().into_owned())
            .map(|path| (path.clone(), before.get(&path).cloned()))
            .collect())
    }
}
