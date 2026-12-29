use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::{Snapshot, SnapshotKind};

#[derive(Clone, Debug, Serialize)]
pub struct SnapshotResource {
    pub fingerprint: String,
    pub kind: SnapshotKind,
    pub rows: Option<i64>,
    pub size: i64,
    pub commit: String,
    pub environment: String,
    pub run: Option<Uuid>,
    pub built_at: Timestamp,
    pub duration: f64,
}

impl From<&Snapshot> for SnapshotResource {
    fn from(snapshot: &Snapshot) -> Self {
        Self {
            fingerprint: snapshot.fingerprint.clone(),
            kind: snapshot.kind,
            rows: snapshot.rows,
            size: snapshot.size,
            commit: snapshot.commit.clone(),
            environment: snapshot.environment.clone(),
            run: snapshot.run_id,
            built_at: snapshot.built_at,
            duration: snapshot.duration,
        }
    }
}
