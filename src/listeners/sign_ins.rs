use laravel::auth::events::LoggedIn;
use laravel::event::{Event, listener};

use crate::models::{AuditEntry, User};

/// Every sign-in is in the audit log, whichever way somebody came.
#[listener]
pub async fn record(event: Event<LoggedIn<User>>) -> laravel::Result<()> {
    AuditEntry::note(&event.user, "sign_in", "", "", "").await
}
