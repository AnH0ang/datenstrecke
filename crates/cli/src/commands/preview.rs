use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::Refusal;
use datenstrecke_engine::preview::{self, PreviewRequest};

use super::options::Options;

/// The first rows of a dataset. What it reads is cut at 100,000 rows.
#[derive(Args)]
pub struct Preview {
    dataset: String,
    #[arg(long, default_value_t = 10)]
    rows: u32,
    #[command(flatten)]
    options: Options,
}

impl Preview {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        // SAFETY: nothing else runs in this process yet that reads or writes the environment.
        unsafe {
            std::env::set_var("POLARS_FMT_MAX_ROWS", self.rows.to_string());
            std::env::set_var("POLARS_FMT_MAX_COLS", "-1");
        }

        let workspace = match self.options.valid()? {
            Ok(workspace) => workspace,
            Err(code) => return Ok(code),
        };

        if !workspace.project.datasets().contains_key(&self.dataset) {
            return Err(Refusal::new(format!("No dataset {}", self.dataset)));
        }

        let request = PreviewRequest {
            node: self.dataset,
            rows: self.rows,
            ..PreviewRequest::default()
        };
        let (rows, _) = preview::read(&workspace, &request)?;
        println!("{rows}");

        Ok(ExitCode::SUCCESS)
    }
}
