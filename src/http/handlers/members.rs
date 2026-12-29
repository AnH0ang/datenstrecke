use laravel::http::{Created, NoContent};
use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use crate::access::{Environments, PrincipalKind};
use crate::actions::access::{self, Invitation};
use crate::http::middleware::Caller;
use crate::http::resources::{MemberResource, PrincipalResource, RoleResource};
use crate::models::{Group, Project, Role, RoleBinding, User};

#[derive(Serialize)]
pub struct Members {
    bindings: Vec<MemberResource>,
    /// Everybody who could get a role.
    principals: Vec<PrincipalResource>,
    roles: Vec<RoleResource>,
}

impl Members {
    /// Of a project, or of the instance.
    pub(in crate::http::handlers) async fn of(project: Option<&Project>) -> laravel::Result<Self> {
        let bindings = RoleBinding::given(project).await?;
        let (people, groups) = (
            User::people().get().await?,
            Group::query().order_by(Group::name).get().await?,
        );
        let accounts = match project {
            Some(project) => project.service_accounts().get().await?,
            None => Vec::new(),
        };
        let roles = Role::on_offer().await?.into_iter();

        Ok(Self {
            bindings: bindings.iter().filter_map(MemberResource::of).collect(),
            principals: people
                .iter()
                .map(PrincipalResource::from)
                .chain(groups.iter().map(PrincipalResource::from))
                .chain(accounts.iter().map(PrincipalResource::from))
                .collect(),
            roles: roles
                .filter(|role| project.is_none() || !role.is_instance_role())
                .map(RoleResource::from)
                .collect(),
        })
    }
}

/// The roles that were given in a project, everybody who could get one, and the roles to choose from.
pub async fn index(project: Project) -> laravel::Result<Json<Members>> {
    Ok(Json(Members::of(Some(&project)).await?))
}

#[laravel::input]
#[validate(authenticated)]
pub struct GiveRole {
    kind: PrincipalKind,
    /// An id, or the e-mail address of a person or the name of a group.
    #[validate(required, max_length(254))]
    principal: String,
    role: Uuid,
    #[serde(default = "everywhere")]
    environments: Environments,
}

const fn everywhere() -> Environments {
    Environments::All
}

impl GiveRole {
    pub(in crate::http::handlers) async fn send(
        self,
        project: Option<&Project>,
        caller: &Caller,
    ) -> laravel::Result<MemberResource> {
        let invitation = Invitation {
            kind: self.kind,
            principal: self.principal,
            role: self.role,
            environments: self.environments,
        };
        let mut binding = invitation.send(project, &caller.grants).await?;
        binding
            .load((RoleBinding::role, RoleBinding::user, RoleBinding::group))
            .await?;

        MemberResource::of(&binding).or_abort(404)
    }
}

/// Gives a person, a group or a service account a role in a project. The caller has to hold all of its scopes.
pub async fn store(
    project: Project,
    caller: Caller,
    Valid(input): Valid<GiveRole>,
) -> laravel::Result<Created<MemberResource>> {
    Ok(Created(input.send(Some(&project), &caller).await?))
}

/// Takes away a role that was given in a project. The account or the group stays.
pub async fn destroy(project: Project, Params((_, id)): Params<(String, Uuid)>) -> laravel::Result<NoContent> {
    let binding = RoleBinding::visible(Some(&project))
        .filter(RoleBinding::id.eq(id))
        .first_or_fail()
        .await?;
    access::unbind(binding).await?;

    Ok(NoContent)
}
