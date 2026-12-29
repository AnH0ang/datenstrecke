use crate::access::{Environments, Grants};
use crate::support::Problem;

/// Nobody can hand out more than they hold themselves.
pub fn ceiling(giver: &Grants, scopes: &[String], project: &str, environments: Environments) -> Result<(), Problem> {
    for environment in environments.sides() {
        if let Some(scope) = scopes.iter().find(|scope| !giver.cover(scope, project, environment)) {
            return Err(Problem::new(
                "grant_ceiling",
                format!("You do not hold {scope}, so you cannot grant it"),
            ));
        }
    }

    Ok(())
}
