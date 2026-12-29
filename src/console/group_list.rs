use laravel::console::{Console, command};
use laravel::prelude::*;

use crate::models::{Group, User};

/// List the groups with their members.
#[command("group:list")]
pub async fn group_list(console: &mut Console) -> laravel::Result<()> {
    let groups = Group::query()
        .with(Group::members.query(|members| members.order_by(User::email)))
        .order_by(Group::name)
        .get()
        .await?;
    let rows = groups.iter().map(|group| {
        let members: Vec<_> = group.members.iter().map(User::address).collect();

        [group.name.clone(), members.join(", ")]
    });
    console.table(["Group", "Members"], rows);

    Ok(())
}
