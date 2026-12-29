use std::collections::HashMap;
use std::sync::{Arc, Mutex, PoisonError};

use laravel::container::singleton;
use laravel::str::Uuid;
use tokio::sync::Notify;

/// The sessions that this process has, each with what stops it.
#[derive(Default)]
pub struct Sessions(Mutex<HashMap<Uuid, Arc<Notify>>>);

#[singleton]
async fn sessions() -> laravel::Result<Sessions> {
    Ok(Sessions::default())
}

impl Sessions {
    /// Adds a session. A second request to start the same one gets nothing.
    pub fn open(&self, id: Uuid) -> Option<Arc<Notify>> {
        let mut sessions = self.0.lock().unwrap_or_else(PoisonError::into_inner);

        if sessions.contains_key(&id) {
            return None;
        }

        Some(Arc::clone(sessions.entry(id).or_default()))
    }

    pub fn close(&self, id: Uuid) {
        self.0.lock().unwrap_or_else(PoisonError::into_inner).remove(&id);
    }

    /// Stops a session, if this process has it.
    pub fn stop(&self, id: Uuid) {
        if let Some(stop) = self.0.lock().unwrap_or_else(PoisonError::into_inner).get(&id) {
            stop.notify_one();
        }
    }

    pub fn ids(&self) -> Vec<Uuid> {
        self.0
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .keys()
            .copied()
            .collect()
    }
}
