//! Snapshots as rows that lists can read, and which of them is the current one.

mod collect;
mod point;
mod record;

pub use collect::collect;
pub use point::{copy, point};
pub use record::{manifests, record};
