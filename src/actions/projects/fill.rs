use std::collections::BTreeMap;
use std::path::Path;

use datenstrecke_engine::flow::MANIFEST;
use datenstrecke_engine::templates::{Bindings, Template, described};
use laravel::model::create;
use serde_json::Value;

use super::Origin;
use crate::config::Paths;
use crate::models::{Binding, BindingKind, Connection, Project, User};
use crate::services::git::{Author, MAIN, Repository};
use crate::services::{blocking, engine};
use crate::support::Problem;

/// Makes the repository of a new project, with the demo data and the connections of its template.
pub async fn fill(project: &Project, origin: Origin, actor: &User) -> laravel::Result<()> {
    put_aside(project).await?;

    match origin {
        Origin::Remote { url, token } => {
            let slug = project.slug.clone();
            blocking(move || Repository::clone_from(&slug, &url, token.as_deref()).map(drop)).await
        }
        Origin::Template(template) => {
            let (slug, description) = (project.slug.clone(), project.description.clone());
            let (data, author) = (project.data_folder(), Author::from(actor));
            let connections = template.connections(&data);
            blocking(move || start(template, &slug, &description, &data, &author)).await?;

            for (name, bindings) in connections {
                connect(project, name, bindings).await?;
            }

            Ok(())
        }
    }
}

/// Files under the name of a new project belong to nobody here, for example after a crash, or because the database is a
/// new one. They get another name, because nobody has said that they can go.
async fn put_aside(project: &Project) -> laravel::Result<()> {
    let (slug, data) = (project.slug.clone(), project.data_folder());
    let other = format!("{slug}.{}", laravel::now().timestamp().as_second());

    blocking(move || {
        Repository::rename(&slug, &other)?;

        if data.exists() {
            tracing::warn!(project = slug, "files of an earlier project are now in {other}");
            std::fs::rename(&data, data.with_file_name(other))?;
        }

        Ok(())
    })
    .await
}

/// Deletes all files of a project: its repository, its data and its snapshots.
pub async fn clear(project: &Project) -> laravel::Result<()> {
    let (slug, shelf, data) = (
        project.slug.clone(),
        engine::Shelf::from(project),
        project.data_folder(),
    );

    blocking(move || {
        Repository::delete(&slug)?;

        if data.exists() {
            std::fs::remove_dir_all(&data)?;
        }

        engine::discard(&shelf)
    })
    .await
}

/// The first commit, and the data that it reads.
fn start(template: &dyn Template, slug: &str, description: &str, data: &Path, author: &Author) -> laravel::Result<()> {
    let package = std::path::absolute(&laravel::config().section::<Paths>().package)?;
    let mut files = template.files(slug, Some(&package));

    if !description.is_empty()
        && let Some(manifest) = files.get_mut(MANIFEST)
    {
        *manifest = described(manifest, description).map_err(Problem::from)?;
    }

    let changes = files.into_iter().map(|(path, text)| (path, Some(text))).collect();
    Repository::create(slug)?.write(MAIN, &changes, "Create the project", author, None)?;
    template.seed(data, &data.join("uploads")).map_err(Problem::from)?;

    for (_, bindings) in template.connections(data) {
        for root in [bindings.prod, bindings.dev]
            .iter()
            .filter_map(|binding| binding["root"].as_str())
        {
            std::fs::create_dir_all(data.join(root))?;
        }
    }

    Ok(())
}

async fn connect(project: &Project, name: &str, bindings: Bindings) -> laravel::Result<()> {
    let connection = create!(Connection {
        project_id: project.id,
        name,
        description: "Demo data",
    })
    .await?;

    for (kind, mut config) in [(BindingKind::Prod, bindings.prod), (BindingKind::Dev, bindings.dev)] {
        let driver = config.as_object_mut().and_then(|config| config.remove("type"));
        create!(Binding {
            connection_id: connection.id,
            kind,
            driver: driver.as_ref().and_then(Value::as_str).unwrap_or_default(),
            config,
            secrets: BTreeMap::new(),
        })
        .await?;
    }

    Ok(())
}
