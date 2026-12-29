use super::Scope;

/// A role that every installation has, as this version defines it.
pub struct Preset {
    pub name: &'static str,
    pub description: &'static str,
    scopes: fn() -> Vec<Scope>,
}

pub const PRESETS: &[Preset] = &[
    Preset {
        name: "viewer",
        description: "Sees everything but rows and secrets",
        scopes: viewer,
    },
    Preset {
        name: "analyst",
        description: "Builds flows without code",
        scopes: analyst,
    },
    Preset {
        name: "developer",
        description: "Writes code and notebooks as well",
        scopes: developer,
    },
    Preset {
        name: "operator",
        description: "Publishes, approves and keeps prod healthy",
        scopes: operator,
    },
    Preset {
        name: "admin",
        description: "Every scope of a project",
        scopes: admin,
    },
    Preset {
        name: "project-creator",
        description: "Creates projects",
        scopes: || vec![Scope::ProjectCreate],
    },
    Preset {
        name: "instance-admin",
        description: "Every scope on the instance and in every project",
        scopes: Vec::new,
    },
    Preset {
        name: "trigger",
        description: "What the built-in trigger account needs",
        scopes: || vec![Scope::FlowRun, Scope::ConnectionUse],
    },
];

impl Preset {
    pub fn scopes(&self) -> Vec<String> {
        let scopes = (self.scopes)();

        // Only the administrator of the instance has no list, because that role also covers scopes of later versions...
        if scopes.is_empty() {
            return vec!["*".to_owned()];
        }

        scopes.iter().map(|scope| scope.name().to_owned()).collect()
    }
}

fn viewer() -> Vec<Scope> {
    vec![
        Scope::ProjectRead,
        Scope::FlowRead,
        Scope::RunRead,
        Scope::DatasetRead,
        Scope::ModelRead,
        Scope::ConnectionRead,
        Scope::MemberRead,
    ]
}

fn analyst() -> Vec<Scope> {
    let mut scopes = viewer();
    scopes.extend([
        Scope::FlowWrite,
        Scope::ModelWrite,
        Scope::FlowRun,
        Scope::RunCancel,
        Scope::DatasetPreview,
        Scope::ConnectionUse,
        Scope::AssistantUse,
    ]);
    scopes
}

fn developer() -> Vec<Scope> {
    let mut scopes = analyst();
    scopes.extend([Scope::CodeWrite, Scope::NotebookRun, Scope::DatasetExport]);
    scopes
}

fn operator() -> Vec<Scope> {
    let mut scopes = viewer();
    scopes.extend([
        Scope::FlowPublish,
        Scope::FlowRun,
        Scope::RunCancel,
        Scope::RunApprove,
        Scope::ModelWrite,
        Scope::ModelPromote,
        Scope::TriggerWrite,
        Scope::DatasetPreview,
        Scope::ConnectionUse,
        Scope::AssistantUse,
    ]);
    scopes
}

fn admin() -> Vec<Scope> {
    Scope::ALL
        .iter()
        .copied()
        .filter(|scope| !scope.is_instance_only())
        .collect()
}
