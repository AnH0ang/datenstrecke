use serde::{Deserialize, Serialize};

use crate::support::Problem;

macro_rules! scopes {
    ($($scope:ident = $name:literal, $description:literal;)+) => {
        /// What a request may do. The names are part of the API: they are added and deprecated, never renamed.
        #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
        pub enum Scope {
            $(#[serde(rename = $name)] $scope,)+
        }

        impl Scope {
            pub const ALL: &[Self] = &[$(Self::$scope,)+];

            pub const fn name(self) -> &'static str {
                match self { $(Self::$scope => $name,)+ }
            }

            pub const fn description(self) -> &'static str {
                match self { $(Self::$scope => $description,)+ }
            }
        }
    };
}

scopes! {
    ProjectRead = "project:read", "See the project and its settings";
    ProjectUpdate = "project:update", "Change project settings";
    ProjectDelete = "project:delete", "Delete the project";
    FlowRead = "flow:read", "Read files, the graph and diffs";
    FlowWrite = "flow:write", "Commit YAML files to unprotected branches";
    CodeWrite = "code:write", "Commit Python files, code in flows, notebooks and dependencies";
    FlowPublish = "flow:publish", "Merge into main";
    FlowRun = "flow:run", "Start builds";
    RunRead = "run:read", "See runs, plans and logs";
    RunCancel = "run:cancel", "Cancel runs";
    RunApprove = "run:approve", "Approve or reject waiting snapshots";
    DatasetRead = "dataset:read", "See schemas, statistics, correlations, check results and lineage";
    DatasetPreview = "dataset:preview", "See rows, draw charts and run queries";
    DatasetExport = "dataset:export", "Download whole snapshots";
    ModelRead = "model:read", "See model versions and metrics";
    ModelWrite = "model:write", "Write notes, tags and the card of a model";
    ModelPromote = "model:promote", "Move a model pointer forward or back";
    NotebookRun = "notebook:run", "Open notebook sessions";
    TriggerWrite = "trigger:write", "Pause and resume triggers";
    ConnectionRead = "connection:read", "See connection names and non-secret settings";
    ConnectionUse = "connection:use", "Run builds that read or write through connections";
    ConnectionWrite = "connection:write", "Create and change connections and their secrets";
    AssistantUse = "assistant:use", "Chat with the assistant, which sends parts of the project to a language model";
    MemberRead = "member:read", "See role bindings";
    MemberWrite = "member:write", "Change role bindings";
    TokenWrite = "token:write", "Create and revoke tokens and service accounts";
    AuditRead = "audit:read", "Read the audit log";
    ProjectCreate = "project:create", "Create projects";
    RoleWrite = "role:write", "Create and change custom roles";
    PoolWrite = "pool:write", "Name and describe pools";
    InstanceAdmin = "instance:admin", "Administer the instance";
}

impl Scope {
    /// Whether it only exists on the instance, and not in a project.
    pub const fn is_instance_only(self) -> bool {
        matches!(
            self,
            Self::ProjectCreate | Self::RoleWrite | Self::PoolWrite | Self::InstanceAdmin
        )
    }

    /// Whether it can be held in `prod` and not in the environments of branches, or the other way round.
    pub const fn is_per_environment(self) -> bool {
        matches!(
            self,
            Self::FlowRun
                | Self::RunRead
                | Self::RunCancel
                | Self::RunApprove
                | Self::DatasetRead
                | Self::DatasetPreview
                | Self::DatasetExport
                | Self::ModelRead
                | Self::ModelPromote
                | Self::NotebookRun
                | Self::ConnectionUse
        )
    }

    /// Whether a pattern of a role or a token, such as `dataset:*`, covers it.
    pub fn is_covered_by(self, pattern: &str) -> bool {
        covers(pattern, self.name())
    }
}

/// Whether a pattern covers a name, or everything that another pattern covers. `*` stands for any text at the end.
pub fn covers(pattern: &str, name: &str) -> bool {
    match pattern.strip_suffix('*') {
        Some(start) => name.starts_with(start),
        None => pattern == name,
    }
}

/// Refuses a pattern that covers nothing, such as a scope with a typing error.
pub fn check_scopes(patterns: &[String]) -> Result<(), Problem> {
    let unknown = patterns
        .iter()
        .find(|pattern| !Scope::ALL.iter().any(|scope| scope.is_covered_by(pattern)));

    match unknown {
        Some(pattern) => Err(Problem::new("unknown_scope", format!("Unknown scope {pattern}"))),
        None => Ok(()),
    }
}

impl std::fmt::Display for Scope {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(self.name())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_pattern_covers_what_starts_like_it() {
        assert!(Scope::DatasetRead.is_covered_by("dataset:*"));
        assert!(Scope::DatasetRead.is_covered_by("*"));
        assert!(!Scope::DatasetRead.is_covered_by("model:*"));
        assert!(covers("dataset:*", "dataset:*"));
        assert!(!covers("dataset:read", "dataset:*"));
    }

    #[test]
    fn the_json_name_is_the_name() {
        for scope in Scope::ALL {
            assert_eq!(serde_json::to_value(scope).unwrap(), scope.name());
        }
    }
}
