//! The files that people have uploaded. Flows read them through the connection `project`, which every project has.

use std::fs::{File, Permissions};
use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use regex::Regex;
use serde::Serialize;

use crate::support::Problem;

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Upload {
    pub name: String,
    pub size: u64,
}

fn folder(data: &Path) -> PathBuf {
    data.join("uploads")
}

/// A name that stays in its folder, and that a shell or a flow can write down.
fn is_name(name: &str) -> bool {
    static VALID: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"\A[A-Za-z0-9][A-Za-z0-9._ -]{0,199}\z").expect("the pattern is fixed"));

    VALID.is_match(name)
}

/// The uploads of a project, whose data is in the folder `data`.
pub fn list(data: &Path) -> laravel::Result<Vec<Upload>> {
    let folder = folder(data);

    if !folder.exists() {
        return Ok(Vec::new());
    }

    let mut found = Vec::new();

    for entry in std::fs::read_dir(folder)? {
        let entry = entry?;
        let about = entry.metadata()?;

        if about.is_file() {
            found.push(Upload {
                name: entry.file_name().to_string_lossy().into_owned(),
                size: about.len(),
            });
        }
    }

    found.sort_by(|one, other| one.name.cmp(&other.name));

    Ok(found)
}

/// Keeps a file under a name. Whoever reads the file that had this name before reads it to its end.
pub fn keep(data: &Path, name: &str, file: &Path) -> laravel::Result<()> {
    if !is_name(name) {
        return Err(Problem::new("invalid_path", format!("'{name}' is not a valid file name")).into());
    }

    std::fs::create_dir_all(folder(data))?;
    // Next to the folder and not in it, because a flow may read every file in there.
    let mut draft = tempfile::Builder::new()
        .prefix(".upload-")
        .permissions(readable())
        .tempfile_in(data)?;
    std::io::copy(&mut File::open(file)?, &mut draft)?;
    draft.persist(folder(data).join(name)).map_err(|error| error.error)?;

    Ok(())
}

/// Other processes read the file as well, and they can belong to another user.
fn readable() -> Permissions {
    std::os::unix::fs::PermissionsExt::from_mode(0o644)
}

pub fn delete(data: &Path, name: &str) -> laravel::Result<()> {
    let file = folder(data).join(name);

    if !is_name(name) || !file.is_file() {
        return Err(Problem::missing("unknown_file", format!("No file {name}")).into());
    }

    Ok(std::fs::remove_file(file)?)
}
