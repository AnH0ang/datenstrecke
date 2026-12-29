//! What a project reads from and writes to outside of the store, and where its messages go.

mod channels;
mod probe;
mod save;

pub use channels::NewChannel;
pub use probe::{Probe, probe};
pub use save::NewConnection;

use laravel::validation::InvalidInput;

/// Files refer to connections and channels by their names.
fn check_name(name: &str) -> Result<(), InvalidInput> {
    let mut letters = name.chars();
    let fits = letters.next().is_some_and(|first| first.is_ascii_lowercase())
        && letters.all(|sign| sign.is_ascii_lowercase() || sign.is_ascii_digit() || matches!(sign, '-' | '_'));

    if !fits {
        return Err(InvalidInput::new().with("name", "Use lower-case letters, digits, - and _"));
    }

    if name.len() > 64 {
        return Err(InvalidInput::new().with("name", "The name has 64 characters at most"));
    }

    Ok(())
}
