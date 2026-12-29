mod build;
mod check;
mod export;
mod fmt;
mod init;
mod mcp;
mod migrate;
mod options;
mod plan;
mod preview;
mod push;
mod remote;
mod serve;
mod test;

use std::process::ExitCode;

use clap::Subcommand;
use datenstrecke_engine::Refusal;

#[derive(Subcommand)]
pub enum Command {
    /// Create a project from a template.
    Init(init::Init),
    /// Validate files, references, expressions and derived schemas, without reading data.
    Check(check::Check),
    /// Show what a build would do, and why.
    Plan(plan::Plan),
    /// Bring datasets up to date, in this process or on the server.
    Build(build::Build),
    /// Print the first rows of a dataset.
    Preview(preview::Preview),
    /// Print a query or sql transform as Polars code, or the training of a model as a notebook.
    Export(export::Export),
    /// Run the flow tests in tests/*.yaml against their fixtures.
    Test(test::Test),
    /// Rewrite YAML files in the canonical style.
    Fmt(fmt::Fmt),
    /// Upgrade files to the current format version.
    Migrate(migrate::Migrate),
    /// Commit the files of this folder to a branch on the server.
    Push(push::Push),
    /// Serve the tools with which an AI agent works on a project of the server, on stdin and stdout.
    Mcp(mcp::Mcp),
    /// Answer the Python of notebooks and scripts on this machine.
    Serve(serve::Serve),
}

impl Command {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        match self {
            Self::Init(command) => command.run(),
            Self::Check(command) => command.run(),
            Self::Plan(command) => command.run(),
            Self::Build(command) => command.run(),
            Self::Preview(command) => command.run(),
            Self::Export(command) => command.run(),
            Self::Test(command) => command.run(),
            Self::Fmt(command) => command.run(),
            Self::Migrate(command) => command.run(),
            Self::Push(command) => command.run(),
            Self::Mcp(command) => command.run(),
            Self::Serve(command) => command.run(),
        }
    }
}
