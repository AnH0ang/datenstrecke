//! The command line. Exit code 0 is success, 1 a failed step, check or test, 2 an invalid project.

mod commands;
mod python;

use std::process::ExitCode;

use clap::Parser;
use commands::Command;

/// Polars asks for much memory from many threads, and the allocator of the system is slow at that.
#[global_allocator]
static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;

/// Build Polars pipelines and models from files.
#[derive(Parser)]
#[command(name = "datenstrecke", version)]
struct Arguments {
    #[command(subcommand)]
    command: Command,
}

fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::try_from_default_env().unwrap_or_else(|_| "error".into()))
        .with_writer(std::io::stderr)
        .without_time()
        .init();

    datenstrecke_engine::warnings_quiet();

    match Arguments::parse().command.run() {
        Ok(code) => code,
        Err(error) => {
            eprintln!("error  {error}");
            ExitCode::from(2)
        }
    }
}
