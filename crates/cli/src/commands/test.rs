use std::process::ExitCode;

use clap::Args;
use datenstrecke_engine::{Refusal, flowtest};

use super::options::Options;

/// Run the flow tests in tests/*.yaml against their fixtures.
#[derive(Args)]
pub struct Test {
    #[command(flatten)]
    options: Options,
}

impl Test {
    pub fn run(self) -> Result<ExitCode, Refusal> {
        let workspace = match self.options.valid()? {
            Ok(workspace) => workspace,
            Err(code) => return Ok(code),
        };
        let results = flowtest::run(&workspace, self.options.local()?.root());
        let passed = results.iter().filter(|result| result.passed).count();

        for result in &results {
            println!(
                "  {}  {}  ({})",
                if result.passed { "pass" } else { "FAIL" },
                result.name,
                result.file
            );

            if !result.passed {
                println!("{}", result.message);
            }
        }

        println!("{passed} of {} tests passed", results.len());

        Ok(if passed == results.len() {
            ExitCode::SUCCESS
        } else {
            ExitCode::from(1)
        })
    }
}
