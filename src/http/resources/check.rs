use laravel::str::Uuid;
use laravel::time::Timestamp;
use serde::Serialize;

use crate::models::{CheckResult, CheckStatus, Severity};

#[derive(Clone, Debug, Serialize)]
pub struct CheckResource {
    pub node: String,
    pub index: i32,
    #[serde(rename = "type")]
    pub kind: String,
    pub label: String,
    pub severity: Severity,
    pub status: CheckStatus,
    pub detail: String,
    pub value: Option<f64>,
    pub fingerprint: String,
    pub run: Option<Uuid>,
    pub created_at: Timestamp,
}

impl From<CheckResult> for CheckResource {
    fn from(check: CheckResult) -> Self {
        Self {
            node: check.node,
            index: check.place,
            kind: check.kind,
            label: check.label,
            severity: check.severity,
            status: check.status,
            detail: check.detail,
            value: check.value,
            fingerprint: check.fingerprint,
            run: check.run_id,
            created_at: check.created_at,
        }
    }
}
