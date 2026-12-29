use laravel::db;
use laravel::str::Uuid;

use super::{Principal, bind, ceiling};
use crate::access::{Environments, Grants, PrincipalKind};
use crate::models::{Project, Role, RoleBinding};

/// A role for somebody, given by somebody else.
pub struct Invitation {
    pub kind: PrincipalKind,
    /// An id, or the address of a person or the name of a group.
    pub principal: String,
    pub role: Uuid,
    pub environments: Environments,
}

impl Invitation {
    /// Gives the role, in a project or on the instance. When it is refused, no account or group is left behind.
    pub async fn send(self, project: Option<&Project>, giver: &Grants) -> laravel::Result<RoleBinding> {
        db::transaction(async |_| {
            let role = Role::query()
                .filter(Role::id.eq(self.role) & Role::name.ne(Role::TRIGGER))
                .first_or_fail()
                .await?;
            let place = project.map_or("", |project| project.slug.as_str());
            ceiling(giver, &role.scopes, place, self.environments)?;
            let principal = Principal::find_or_expect(self.kind, &self.principal, project).await?;

            bind(&role, &principal, project, self.environments).await
        })
        .await
    }
}
