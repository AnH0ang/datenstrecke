//! What the operator does on the server. `docker compose exec web datenstrecke-server list` shows every command.

mod environments_warm;
mod group_add;
mod group_create;
mod group_delete;
mod group_list;
mod group_remove;
mod holder;
mod role_grant;
mod role_revoke;
mod setup;
mod user_activate;
mod user_create;
mod user_deactivate;
mod user_list;
mod user_password;

use laravel::schedule::{self, Schedule};

use crate::actions::triggers;
use crate::jobs::CollectSnapshots;

#[schedule::tasks]
fn schedule(schedule: &mut Schedule) {
    schedule
        .call(triggers::fire_due)
        .name("fire-triggers")
        .every_minute()
        .on_one_runner();
    schedule
        .job(CollectSnapshots)
        .name("collect-snapshots")
        .daily_at("03:17")
        .on_one_runner();
}
