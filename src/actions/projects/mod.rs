//! The life of a project: its row, its files on the disk, and the copy of its repository on a git host.

mod create;
mod delete;
mod describe;
mod fill;
mod people;
mod push;

pub use create::{NewProject, Origin};
pub use delete::delete;
pub use describe::describe;
pub use push::push;
