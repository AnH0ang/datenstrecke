use std::collections::VecDeque;
use std::process::Stdio;
use std::sync::{Arc, Mutex};

use datenstrecke_engine::Refusal;
use tokio::io::{AsyncBufReadExt, AsyncRead, BufReader};
use tokio::process::{Child, Command};
use tokio::sync::{Notify, Semaphore};

use crate::api::Shared;
use crate::errand::Job;
use crate::host::Options;

/// Where a job is put for a process, and where the process picks it up.
#[derive(Default)]
pub struct Desk {
    job: Mutex<Option<Arc<Job>>>,
    ready: Notify,
}

impl Desk {
    fn put(&self, job: Arc<Job>) {
        if let Ok(mut place) = self.job.lock() {
            *place = Some(job);
        }

        self.ready.notify_one();
    }

    /// Takes a job away, because its answer is there. A process asks for the next one right after it has answered, and
    /// must not find the same one again.
    pub fn finish(&self, id: &str) -> Option<Arc<Job>> {
        self.job.lock().ok()?.take_if(|job| job.id == id)
    }

    pub fn job(&self) -> Option<Arc<Job>> {
        self.job.lock().ok()?.clone()
    }

    pub async fn take(&self) -> Arc<Job> {
        loop {
            let ready = self.ready.notified();

            if let Some(job) = self.job() {
                return job;
            }

            ready.await;
        }
    }
}

/// Gets every line that a process writes.
pub type Log = Arc<dyn Fn(&str) + Send + Sync>;

/// The last line that a process writes to each of its two streams before it answers.
const END: &str = "\u{4}end of output";

/// The last lines of a process, and who else wants them.
#[derive(Default)]
struct Lines {
    last: VecDeque<String>,
    log: Option<Log>,
}

/// One Python process. It does one thing after the other, until it says that it ends.
pub struct Worker {
    token: String,
    desk: Arc<Desk>,
    child: Child,
    lines: Arc<Mutex<Lines>>,
    /// One permit for each stream that has come to its end.
    ended: Arc<Semaphore>,
    shared: Arc<Shared>,
    /// What it has imported already.
    pub state: State,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    /// It imports what a model needs, which takes seconds. Nothing else should wait for that.
    Preparing,
    /// It has what a model needs.
    Loaded,
    Light,
}

impl Worker {
    /// Starts a process that does its imports and then waits. `warm` names the modules that it imports beforehand.
    pub fn start(options: &Options, address: &str, warm: &str, shared: &Arc<Shared>) -> Result<Self, Refusal> {
        let (program, arguments) = options
            .command
            .split_first()
            .ok_or_else(|| Refusal::new("No Python is set up"))?;
        let token = uuid::Uuid::new_v4().simple().to_string();
        let desk = Arc::new(Desk::default());
        shared.open(&token, Arc::clone(&desk));
        // The process runs code of the project. It gets nothing of this one that it is not meant to have.
        let mut child = Command::new(program)
            .args(arguments)
            .current_dir(&options.folder)
            .env_clear()
            .envs(options.environment.iter().cloned())
            .env("DATENSTRECKE_BRIDGE", address)
            .env("DATENSTRECKE_BRIDGE_TOKEN", &token)
            .env("DATENSTRECKE_WARM", warm)
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|error| {
                shared.close(&token);
                Refusal::new(format!("Python did not start: {program}: {error}")).with_code("python")
            })?;
        let lines = Arc::new(Mutex::new(Lines::default()));
        let ended = Arc::new(Semaphore::new(0));
        listen(child.stdout.take(), &lines, &ended);
        listen(child.stderr.take(), &lines, &ended);

        Ok(Self {
            token,
            desk,
            child,
            lines,
            ended,
            shared: Arc::clone(shared),
            state: State::Light,
        })
    }

    /// Whether it is still there.
    pub fn is_alive(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    /// Gives it something to do, and its lines to whoever wants them. The ones from before come first.
    pub fn assign(&self, job: Arc<Job>, log: Option<Log>) {
        if let Ok(mut lines) = self.lines.lock() {
            if let Some(log) = &log {
                lines.last.iter().for_each(|line| log(line));
            }

            lines.log = log;
        }

        self.desk.put(job);
    }

    /// Waits for the lines that are still on their way after an answer. Afterwards nobody gets any more.
    pub async fn silence(&self) {
        let both = self.ended.acquire_many(2);

        if let Ok(Ok(both)) = tokio::time::timeout(std::time::Duration::from_secs(1), both).await {
            // The next answer has an end of its own.
            both.forget();
        } else {
            tracing::debug!("A Python process has not finished its output");
        }

        if let Ok(mut lines) = self.lines.lock() {
            lines.log = None;
        }
    }

    /// Forgets the lines of the last job.
    pub fn forget(&self) {
        if let Ok(mut lines) = self.lines.lock() {
            lines.last.clear();
        }
    }

    /// Waits until the process is gone. That is only good after it has answered.
    pub async fn ended(&mut self) -> Refusal {
        let status = self.child.wait().await;
        // What it wrote last is still on its way.
        tokio::time::sleep(std::time::Duration::from_millis(50)).await;
        let last = self
            .lines
            .lock()
            .map(|lines| lines.last.iter().cloned().collect::<Vec<_>>().join("\n"));
        let how = status.map_or_else(|error| error.to_string(), |status| status.to_string());

        Refusal::new(
            format!(
                "The Python process ended without an answer ({how})\n{}",
                last.unwrap_or_default()
            )
            .trim_end(),
        )
        .with_code("python")
    }

    pub async fn stop(&mut self) {
        // It is about to end by itself, and this is only for one that hangs.
        if tokio::time::timeout(std::time::Duration::from_secs(5), self.child.wait())
            .await
            .is_err()
        {
            self.kill().await;
        }
    }

    pub async fn kill(&mut self) {
        if let Err(error) = self.child.kill().await {
            tracing::warn!("A Python process could not be stopped: {error}");
        }
    }
}

impl Drop for Worker {
    fn drop(&mut self) {
        self.shared.close(&self.token);
    }
}

fn listen(stream: Option<impl AsyncRead + Unpin + Send + 'static>, lines: &Arc<Mutex<Lines>>, ended: &Arc<Semaphore>) {
    const KEPT: usize = 30;
    let Some(stream) = stream else { return };
    let (lines, ended) = (Arc::clone(lines), Arc::clone(ended));

    tokio::spawn(async move {
        let mut stream = BufReader::new(stream).lines();

        while let Ok(Some(line)) = stream.next_line().await {
            // The last line of the project may have no end of its own.
            let (line, last) = line
                .strip_suffix(END)
                .map_or((line.as_str(), false), |rest| (rest, true));

            if last {
                ended.add_permits(1);

                if line.is_empty() {
                    continue;
                }
            }

            let Ok(mut lines) = lines.lock() else { return };

            if let Some(log) = &lines.log {
                log(line);
            }

            if lines.last.len() == KEPT {
                lines.last.pop_front();
            }

            lines.last.push_back(line.to_owned());
        }
    });
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use datenstrecke_engine::expression::Context;
    use datenstrecke_engine::python::{Errand, Kind};
    use datenstrecke_engine::transforms::Frames;
    use indexmap::IndexMap;
    use serde_json::Value;

    use super::*;
    use crate::errand::Reply;

    fn job(context: &Context) -> Job {
        let errand = Errand {
            kind: Kind::Check,
            settings: Value::Null,
            tables: Frames::default(),
            models: IndexMap::default(),
            context,
            tags: IndexMap::default(),
        };

        Job::new(errand, &Value::Null).unwrap().0
    }

    #[tokio::test]
    async fn an_answered_job_is_not_given_out_again() {
        let (desk, context) = (Desk::default(), Context::default());
        let (first, second) = (Arc::new(job(&context)), Arc::new(job(&context)));
        let reply = || Reply::Done {
            value: Value::Null,
            tables: Vec::new(),
            used: Vec::new(),
            stays: true,
        };
        desk.put(Arc::clone(&first));
        assert_eq!(desk.take().await.id, first.id);
        desk.finish(&first.id).unwrap().answer(reply());

        // It waits, until there is another one. An answer that comes twice does not take that one away.
        let next = tokio::time::timeout(Duration::from_millis(20), desk.take()).await;
        assert!(next.is_err());
        desk.put(Arc::clone(&second));
        assert!(desk.finish(&first.id).is_none());
        assert_eq!(desk.take().await.id, second.id);
    }
}
