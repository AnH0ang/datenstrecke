use std::sync::LazyLock;

use datenstrecke_engine::store::Store;
use laravel::str::Uuid;
use moka::sync::Cache;
use serde::{Deserialize, Serialize};

use crate::config::Paths;
use crate::models::Project;
use crate::support::Problem;

/// Where the snapshots of a project are, and what a process may remember of them. Another process can delete some, or
/// the whole project, and somebody can create a new one with the same name. All of that changes the shelf.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Shelf {
    slug: String,
    project: Uuid,
    cleanups: i64,
}

impl From<&Project> for Shelf {
    fn from(project: &Project) -> Self {
        Self {
            slug: project.slug.clone(),
            project: project.id,
            cleanups: project.cleanups,
        }
    }
}

/// One per shelf, because a store remembers the manifests that it has read.
static STORES: LazyLock<Cache<Shelf, Store>> = LazyLock::new(|| Cache::new(100));

pub fn store(shelf: &Shelf) -> laravel::Result<Store> {
    if let Some(known) = STORES.get(shelf) {
        return Ok(known);
    }

    let config = laravel::config();
    let store = Store::open(&config.section::<Paths>().store, &[], &shelf.slug).map_err(Problem::from)?;
    STORES.insert(shelf.clone(), store.clone());

    Ok(store)
}

/// Deletes every snapshot of a project.
pub fn discard(shelf: &Shelf) -> laravel::Result<()> {
    store(shelf)?.files().delete("").map_err(Problem::from)?;
    STORES.invalidate(shelf);

    Ok(())
}
