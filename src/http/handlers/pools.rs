use laravel::http::NoContent;
use laravel::prelude::*;
use laravel::str::Uuid;
use laravel::time::Timestamp;
use laravel::validation::invalid;
use serde::Serialize;

use crate::actions::pools;
use crate::models::{Pool, Worker};

#[derive(Serialize)]
pub struct Pools {
    pools: Vec<Shown>,
}

#[derive(Serialize)]
struct Shown {
    id: Uuid,
    name: String,
    description: String,
    workers: Vec<Present>,
    running: i64,
}

#[derive(Serialize)]
struct Present {
    identity: String,
    seen_at: Timestamp,
}

/// Pools with their workers. Every form with a pool field needs the names.
pub async fn index() -> laravel::Result<Json<Pools>> {
    let pools = Pool::query().order_by(Pool::name).get().await?;
    let (workers, busy) = (Worker::online().await?, Pool::busy().await?);
    let shown = pools.into_iter().map(|pool| Shown {
        workers: workers
            .iter()
            .filter(|worker| worker.pools.contains(&pool.name))
            .map(|worker| Present {
                identity: worker.id.clone(),
                seen_at: worker.seen_at,
            })
            .collect(),
        running: busy.get(&pool.name).copied().unwrap_or_default(),
        id: pool.id,
        name: pool.name,
        description: pool.description,
    });

    Ok(Json(Pools { pools: shown.collect() }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct Description {
    #[serde(default)]
    #[validate(max_length(200))]
    description: String,
}

#[derive(Serialize)]
pub struct Described {
    name: String,
    description: String,
}

/// Adds a pool, or changes the description of one. The workers that serve it are started separately.
pub async fn update(
    Params(name): Params<String>,
    Valid(input): Valid<Description>,
) -> laravel::Result<Json<Described>> {
    // A worker takes the names as a list with commas...
    let fits = name
        .chars()
        .all(|sign| sign.is_ascii_alphanumeric() || matches!(sign, '-' | '_' | '.'));

    if name.len() > 64 || !fits {
        invalid!(name => "Use up to 64 letters, digits, -, _ and .");
    }

    let pool = pools::describe(&name, &input.description).await?;

    Ok(Json(Described {
        name: pool.name,
        description: pool.description,
    }))
}

/// Takes a pool off the list, which stops none of its workers. The built-in pool cannot be deleted.
pub async fn destroy(Params(name): Params<String>) -> laravel::Result<NoContent> {
    pools::delete(Pool::query().filter(Pool::name.eq(name)).first_or_fail().await?).await?;

    Ok(NoContent)
}
