use std::path::{Component, Path, PathBuf};

use crate::support::Problem;

/// A folder below another one, and never outside of it: not by its name, and not through a symbolic link either.
///
/// The folder itself does not have to be there yet.
pub fn below(base: &Path, name: &str) -> laravel::Result<PathBuf> {
    let base = std::path::absolute(base)?;
    let inside = Path::new(name.trim_matches('/'));

    if !inside
        .components()
        .all(|part| matches!(part, Component::Normal(_) | Component::CurDir))
    {
        return Err(outside().into());
    }

    let folder = base.join(inside);
    // What is not there cannot be a link, so the nearest folder that is there tells where this one leads to...
    let there = folder
        .ancestors()
        .take_while(|folder| folder.starts_with(&base))
        .find(|folder| folder.symlink_metadata().is_ok());

    if let Some(there) = there {
        let (there, base) = (there.canonicalize().map_err(|_| outside())?, base.canonicalize()?);

        if !there.starts_with(base) {
            return Err(outside().into());
        }
    }

    Ok(folder)
}

fn outside() -> Problem {
    Problem::new(
        "invalid_path",
        "The folder must stay inside the data folder of the project",
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_folder_stays_below_its_base() {
        let place = tempfile::tempdir().unwrap();
        let base = place.path().join("shop");
        std::fs::create_dir_all(base.join("more")).unwrap();
        std::fs::create_dir(place.path().join("other")).unwrap();

        for name in ["", "/", "more", "/more/", "more/new", "new/er"] {
            assert!(below(&base, name).unwrap().starts_with(&base), "{name}");
        }

        for name in ["..", "../other", "more/../../other", "/../other"] {
            assert!(below(&base, name).is_err(), "{name}");
        }

        std::os::unix::fs::symlink(place.path().join("other"), base.join("link")).unwrap();
        std::os::unix::fs::symlink(place.path().join("gone"), base.join("broken")).unwrap();

        for name in ["link", "link/new", "broken", "broken/new"] {
            assert!(below(&base, name).is_err(), "{name}");
        }
    }
}
