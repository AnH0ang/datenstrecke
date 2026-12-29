//! Notebooks that people edit. Each session is a server of marimo in the Python of its project, on a copy of the
//! project's files. The table `notebook_sessions` says how it stands, and only one process has it.

mod editor;
mod folder;
mod launch;
mod serve;
mod sessions;
mod watch;

pub use folder::Folder;
pub use launch::{launch, receive};
pub use sessions::Sessions;
pub use watch::{bury, watch};

/// A session ends after so many hours, whether somebody still works in it or not.
pub const LONGEST: i64 = 12;
