use std::collections::BTreeMap;
use std::path::Path;

use datenstrecke_engine::templates::{Example, TEMPLATES};
use laravel::console::{Console, command};

use crate::config::Paths;
use crate::services::{blocking, engine};

/// Install the Python environments of the templates, so that a new project starts at once.
#[command("environments:warm")]
pub async fn environments_warm(console: &mut Console) -> laravel::Result<u8> {
    // The empty template shares its lockfile with an example.
    let examples: BTreeMap<_, _> = TEMPLATES
        .into_iter()
        .map(|template| (template.example().name, template.example()))
        .collect();
    let mut failed = 0;

    for (name, example) in examples {
        console.step(format!("Installing the environment of {name}"));

        match blocking(move || install(example)).await {
            Ok(()) => console.success(format!("The environment of {name} is ready.")),
            Err(error) => {
                console.error(format!("{name}: {error}"));
                failed = 1;
            }
        }
    }

    Ok(failed)
}

fn install(example: &Example) -> laravel::Result<()> {
    let package = std::path::absolute(&laravel::config().section::<Paths>().package)?;
    let files = example.files(example.name, Some(Path::new(&package)));
    let folder = tempfile::tempdir()?;

    for file in ["pyproject.toml", "uv.lock"] {
        std::fs::write(folder.path().join(file), files.get(file).map_or("", String::as_str))?;
    }

    engine::ensure(folder.path())?;

    Ok(())
}
