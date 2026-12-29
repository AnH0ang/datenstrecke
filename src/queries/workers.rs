use std::collections::HashMap;

use laravel::db;
use laravel::prelude::*;

use crate::models::{Pool, Worker};

impl Worker {
    /// The workers that spoke up in the last minute.
    pub async fn online() -> laravel::Result<Vec<Self>> {
        Self::query()
            .filter(Self::seen_at.gt((laravel::now() - 1.minutes()).timestamp()))
            .order_by(Self::id)
            .get()
            .await
    }
}

impl Pool {
    /// How many steps run in each pool that is not idle.
    pub async fn busy() -> laravel::Result<HashMap<String, i64>> {
        let running = db::query!("SELECT pool, count(*) FROM run_steps WHERE status = 'running' GROUP BY pool")
            .select_as::<(String, i64)>()
            .await?;

        Ok(running.into_iter().collect())
    }
}
