//! The life of a run: it is asked for, planned, walked step by step, and finished.
//!
//! The database holds the state. A job plans a run, one job builds each step, and after each of them [`advance`]
//! decides under a lock on the run what can go next.

mod advance;
mod cancel;
mod create;
mod decide;
mod execute;
mod finish;
mod notify;
mod plan;
mod record;

pub use advance::advance;
pub use cancel::cancel;
pub use create::NewRun;
pub use decide::decide;
pub use execute::{Attempted, execute, fail_step};
pub use plan::{fail, plan};
