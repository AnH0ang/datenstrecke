//! Triggers are written in the manifest on `main`. The table holds what a file cannot: whether one is paused, and when
//! it fires next.

mod fire;
mod sync;

pub use fire::{fire_due, run};
pub use sync::{next_time, sync};
