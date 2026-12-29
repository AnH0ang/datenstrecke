use laravel::model::{create, update};

use super::{ceiling, keep_administrator};
use crate::access::{Environments, Grants, check_scopes};
use crate::models::{Role, RoleBinding};
use crate::support::Problem;

/// A set of scopes under a name, for everybody who gets the role.
pub struct NewRole {
    pub name: String,
    pub description: String,
    pub scopes: Vec<String>,
}

impl NewRole {
    pub async fn create(self, author: &Grants) -> laravel::Result<Role> {
        self.check(author)?;

        create!(Role {
            name: self.name,
            description: self.description,
            scopes: self.scopes
        })
        .await
    }

    /// Changes a role for everybody who has it.
    pub async fn replace(self, mut role: Role, author: &Grants) -> laravel::Result<Role> {
        self.check(author)?;

        if role.preset {
            return Err(Problem::new("preset_role", "Preset roles cannot be edited").into());
        }

        keep_administrator(async || {
            update!(role {
                name: self.name,
                description: self.description,
                scopes: self.scopes
            })
            .await?;

            Ok(role)
        })
        .await
    }

    /// A custom role can be used in every project, so its author has to hold the scopes on the instance.
    fn check(&self, author: &Grants) -> Result<(), Problem> {
        check_scopes(&self.scopes)?;

        ceiling(author, &self.scopes, "", Environments::All)
    }
}

pub async fn delete_role(role: Role) -> laravel::Result<()> {
    if role.preset {
        return Err(Problem::new("preset_role", "Preset roles cannot be deleted").into());
    }

    if RoleBinding::query()
        .filter(RoleBinding::role_id.eq(role.id))
        .exists()
        .await?
    {
        let message = "The role is still in use. Remove its bindings first";
        return Err(Problem::new("role_in_use", message).into());
    }

    role.delete().await?;

    Ok(())
}
