use git2::build::RepoBuilder;
use git2::{Cred, FetchOptions, PushOptions, RemoteCallbacks};
use http::Uri;
use http::uri::Scheme;

use super::{MAIN, Repository, failed, folder, path_of};
use crate::support::Problem;

fn callbacks(token: Option<&str>) -> RemoteCallbacks<'_> {
    let mut callbacks = RemoteCallbacks::new();

    if let Some(token) = token {
        callbacks.credentials(move |_, _, _| Cred::userpass_plaintext("x-access-token", token));
    }

    callbacks
}

/// Only addresses on the network. A path or `file://` would read the disk of the server.
pub fn check(url: &str) -> Result<(), Problem> {
    let allowed = url.parse::<Uri>().is_ok_and(|url| {
        url.scheme() == Some(&Scheme::HTTPS)
            && url
                .authority()
                .is_some_and(|authority| !authority.host().is_empty() && !authority.as_str().contains('@'))
    });

    if allowed {
        return Ok(());
    }

    Err(Problem::new(
        "remote_url",
        "Give an https address without a user name or password",
    ))
}

impl Repository {
    pub fn clone_from(slug: &str, url: &str, token: Option<&str>) -> laravel::Result<Self> {
        std::fs::create_dir_all(folder())?;
        let mut options = FetchOptions::new();
        options.remote_callbacks(callbacks(token));
        let git = RepoBuilder::new()
            .bare(true)
            .fetch_options(options)
            .clone(url, &path_of(slug))
            .map_err(|error| Problem::new("clone_failed", format!("Cannot clone {url}: {}", error.message())))?;
        let head = git
            .head()
            .and_then(|head| head.peel_to_commit())
            .map(|commit| commit.id())
            .map_err(|_| Problem::new("empty_remote", format!("{url} has no commits yet")))?;
        let main = format!("refs/heads/{MAIN}");
        git.reference(&main, head, true, "clone")
            .map_err(|error| failed(&error))?;
        git.set_head(&main).map_err(|error| failed(&error))?;

        Ok(Self {
            slug: slug.to_owned(),
            git,
        })
    }

    /// Makes the branches of the remote the ones that are here.
    pub fn push(&self, url: &str, token: Option<&str>) -> Result<(), git2::Error> {
        let mut references = Vec::new();

        for branch in self.git.branches(Some(git2::BranchType::Local))? {
            let (branch, _) = branch?;
            let name = branch.name()?;
            references.push(format!("+refs/heads/{name}:refs/heads/{name}"));
        }

        let mut callbacks = callbacks(token);
        // The host may refuse a single branch, for example because it is protected there.
        callbacks.push_update_reference(|reference, refused| match refused {
            Some(reason) => Err(git2::Error::from_str(&format!("{reference}: {reason}"))),
            None => Ok(()),
        });
        let mut options = PushOptions::new();
        options.remote_callbacks(callbacks);

        self.git.remote_anonymous(url)?.push(&references, Some(&mut options))
    }
}

/// Whether two addresses lead to the same git host.
pub fn same_host(one: &str, other: &str) -> bool {
    let host = |address: &str| address.parse::<Uri>().ok()?.into_parts().authority;

    one == other || host(one).is_some_and(|found| Some(found) == host(other))
}
