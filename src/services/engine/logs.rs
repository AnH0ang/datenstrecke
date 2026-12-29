use std::sync::Mutex;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{Duration, Instant};

use datenstrecke_engine::storage::Storage;

use super::{Shelf, store};
use crate::support::Problem;

/// The log of one step of a run. It goes to the store in pieces, so that somebody can read it while it is written.
pub struct Logs {
    files: Storage,
    written: AtomicU32,
    waiting: Mutex<(String, Instant)>,
}

impl Logs {
    const PAUSE: Duration = Duration::from_secs(2);

    fn files(shelf: &Shelf, run: &str, node: &str) -> laravel::Result<Storage> {
        Ok(store(shelf)?.files().within(&format!(".server/logs/{run}/{node}")))
    }

    pub fn open(shelf: &Shelf, run: &str, node: &str) -> laravel::Result<Self> {
        let files = Self::files(shelf, run, node)?;
        // A second attempt goes on where the first one ended.
        let written = files
            .find("")
            .map_err(Problem::from)?
            .iter()
            .filter_map(|item| number(&item.path))
            .max();

        Ok(Self {
            files,
            written: AtomicU32::new(written.unwrap_or_default()),
            waiting: Mutex::new((String::new(), Instant::now())),
        })
    }

    pub fn line(&self, line: &str) {
        let Ok(mut waiting) = self.waiting.lock() else { return };
        waiting.0.push_str(line);
        waiting.0.push('\n');

        if waiting.1.elapsed() >= Self::PAUSE {
            self.write(&std::mem::take(&mut waiting.0));
            waiting.1 = Instant::now();
        }
    }

    fn write(&self, text: &str) {
        if text.is_empty() {
            return;
        }

        let number = self.written.fetch_add(1, Ordering::Relaxed) + 1;

        // A log that cannot be written is no reason to stop a build.
        if let Err(error) = self.files.write(&format!("{number:08}.log"), text.to_owned()) {
            tracing::warn!("A log could not be written: {error}");
        }
    }

    /// The text after a cursor, and the new cursor.
    pub fn read(shelf: &Shelf, run: &str, node: &str, after: u32) -> laravel::Result<(String, u32)> {
        let files = Self::files(shelf, run, node)?;
        let (mut text, mut last) = (String::new(), after);

        for item in files.find("").map_err(Problem::from)? {
            if let Some(number) = number(&item.path).filter(|number| *number > after)
                && let Some(content) = files.read(&item.path).map_err(Problem::from)?
            {
                text.push_str(&String::from_utf8_lossy(&content));
                last = last.max(number);
            }
        }

        Ok((text, last))
    }
}

impl Drop for Logs {
    fn drop(&mut self) {
        let rest = self
            .waiting
            .get_mut()
            .map(|waiting| std::mem::take(&mut waiting.0))
            .unwrap_or_default();
        self.write(&rest);
    }
}

fn number(path: &str) -> Option<u32> {
    path.strip_suffix(".log")?.parse().ok()
}
