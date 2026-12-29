//! Changes to the files of a branch. The Studio, the command line and notebooks all write them here.

mod create;
mod text;
mod validate;

pub use create::{Committed, Edit, create};
pub use text::{formatted, path_checked};
