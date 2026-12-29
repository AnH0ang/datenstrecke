use std::net::{IpAddr, Ipv4Addr, SocketAddr, TcpListener};
use std::path::Path;

use laravel::prelude::*;
use laravel::process::{Chunks, Process, RunningProcess};
use laravel::stream::StreamExt;
use laravel::task;
use tokio::net::TcpStream;

use super::Folder;
use crate::config::{EngineConfig, Mlflow};
use crate::models::NotebookSession;
use crate::services::engine;
use crate::support::Problem;

/// A server of marimo with one notebook. It goes when this is dropped.
pub struct Editor {
    process: RunningProcess,
    output: Chunks,
    /// The last line that it wrote, which says what went wrong.
    last: String,
    port: u16,
}

impl Editor {
    /// Starts it and waits until it answers. `project` of the session has to be loaded.
    pub async fn start(
        session: &NotebookSession,
        python: &Path,
        folder: &Folder,
        token: &str,
    ) -> laravel::Result<Self> {
        let config = laravel::config();
        let port = TcpListener::bind((nearby(), 0))?.local_addr()?.port();
        let command = [
            python.to_string_lossy().into_owned(),
            "-m".into(),
            "marimo".into(),
            "edit".into(),
            session.path.clone(),
            "--headless".into(),
            "--host".into(),
            // Not further than the server itself, because there is no password.
            config.server.host.clone(),
            "--port".into(),
            port.to_string(),
            "--base-url".into(),
            session.url().trim_end_matches('/').to_owned(),
            // Whoever gets here was let through by the gate.
            "--no-token".into(),
            // It takes no connection from another page than the Studio.
            "--allow-origins".into(),
            config.app.url.trim_end_matches('/').to_owned(),
            // Minutes without anybody who has it open.
            "--timeout".into(),
            "30".into(),
            "--skip-update-check".into(),
        ];
        let mut process = Process::new(command)
            .path(folder.path())
            .without_inheriting_env()
            .envs(engine::surroundings()?)
            .envs(surroundings(session, folder, token))
            .forever()
            .quietly()
            .start()?;
        let mut editor = Self {
            output: process.chunks(),
            process,
            last: String::new(),
            port,
        };
        let failed = |last: &str| {
            let reason = if last.is_empty() { "marimo did not start" } else { last };

            Err(Problem::new("notebook", reason).into())
        };

        task::select! {
            () = answers(port) => Ok(editor),
            () = editor.ended() => failed(&editor.last),
            () = task::sleep(60.seconds()) => failed(&editor.last),
        }
    }

    /// Where the proxy finds it.
    pub fn address(&self) -> String {
        let config = laravel::config();

        format!("{}:{}", config.section::<EngineConfig>().runtime_host, self.port)
    }

    /// Waits until it has ended by itself.
    pub async fn ended(&mut self) {
        while let Some(output) = self.output.next().await {
            self.last.push_str(&output.text());

            if let Some(end) = self.last.trim_end().rfind(['\n', '\r']) {
                self.last.drain(..=end);
            }
        }

        self.last.truncate(self.last.trim_end().len());
    }

    /// Ends it, and everything that it has started.
    pub async fn stop(self) {
        if let Err(error) = self.process.stop(5.seconds()).await {
            tracing::warn!("A notebook did not end as it should: {error}");
        }
    }
}

async fn answers(port: u16) {
    while TcpStream::connect((nearby(), port)).await.is_err() {
        task::sleep(100.milliseconds()).await;
    }
}

/// Where this computer reaches what listens on the address of the server.
fn nearby() -> IpAddr {
    let listens: Option<IpAddr> = laravel::config().server.host.parse().ok();

    listens
        .filter(|address| !address.is_unspecified())
        .unwrap_or(Ipv4Addr::LOCALHOST.into())
}

/// What a notebook finds in its environment, on top of what all code of a project does. It reads snapshots through
/// the API, so it needs neither the store nor any connection.
fn surroundings(session: &NotebookSession, folder: &Folder, token: &str) -> [(&'static str, String); 8] {
    let config = laravel::config();
    let home = folder.home().to_string_lossy().into_owned();
    let server = SocketAddr::new(nearby(), config.server.port);

    [
        ("HOME", home.clone()),
        ("TMPDIR", home),
        ("DATENSTRECKE_URL", format!("http://{server}")),
        ("DATENSTRECKE_TOKEN", token.to_owned()),
        ("DATENSTRECKE_PROJECT", session.project.slug.clone()),
        ("DATENSTRECKE_ENV", session.environment.clone()),
        ("MLFLOW_TRACKING_URI", config.section::<Mlflow>().tracking_uri.clone()),
        ("MLFLOW_WORKSPACE", session.project.slug.clone()),
    ]
}
