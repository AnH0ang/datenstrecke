use std::collections::BTreeMap;

use laravel::db;
use laravel::prelude::*;

use crate::models::{AuditEntry, Project, Role, RoleBinding};

impl Role {
    /// The roles that can be given to somebody, the presets first.
    pub async fn on_offer() -> laravel::Result<Vec<Self>> {
        Self::query()
            .filter(Self::name.ne(Self::TRIGGER))
            .order_by(Self::preset.desc())
            .order_by(Self::created_at)
            .order_by(Self::id)
            .get()
            .await
    }
}

impl RoleBinding {
    /// The roles that were given in a project, or on the instance, with who has them.
    pub async fn given(project: Option<&Project>) -> laravel::Result<Vec<Self>> {
        Self::visible(project)
            .with((Self::role, Self::user, Self::group))
            .order_by(Self::created_at)
            .order_by(Self::id)
            .get()
            .await
    }

    /// Without the one of the triggers, which nobody gave and nobody can take away.
    pub fn visible(project: Option<&Project>) -> db::Builder<Self> {
        Self::query()
            .filter(Self::project_id.eq(project.map(|project| project.id)))
            .filter(Self::role.exists_where(Role::name.ne(Role::TRIGGER)))
    }
}

impl AuditEntry {
    /// The entries of a project, or of the instance and every project, the newest first.
    pub fn log(project: Option<&Project>, search: &str) -> db::Builder<Self> {
        Self::query()
            .when_some(project, |entries, project| {
                entries.filter(Self::project.eq(&project.slug))
            })
            .when(!search.is_empty(), |entries| {
                entries.filter(
                    Self::principal.contains(search) | Self::operation.contains(search) | Self::target.contains(search),
                )
            })
            .order_by(Self::id.desc())
    }
}

impl Project {
    /// Each connection with the datasets on `main` that live in it.
    pub async fn connection_users(&self) -> laravel::Result<BTreeMap<String, Vec<String>>> {
        let definition = self.definition(crate::access::PROD).await?;
        let mut users = BTreeMap::<String, Vec<String>>::new();

        for (name, dataset) in definition.datasets() {
            if let Some(connection) = &dataset.place.connection {
                users.entry(connection.clone()).or_default().push(name.clone());
            }
        }

        Ok(users)
    }
}
