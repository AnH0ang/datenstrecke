use laravel::console::{Console, command};
use laravel::prelude::*;

use crate::models::{Group, User, UserKind};

/// List the accounts of people.
#[command("user:list")]
pub async fn user_list(console: &mut Console) -> laravel::Result<()> {
    let people = User::query()
        .filter(User::kind.eq(UserKind::Person))
        .with(User::groups.query(|groups| groups.order_by(Group::name)))
        .order_by(User::email)
        .get()
        .await?;
    let rows = people.iter().map(|person| {
        let groups: Vec<_> = person.groups.iter().map(|group| group.name.as_str()).collect();

        [
            person.address().to_owned(),
            person.name.clone(),
            groups.join(", "),
            if person.active { "yes" } else { "no" }.to_owned(),
        ]
    });
    console.table(["Address", "Name", "Groups", "Active"], rows);

    Ok(())
}
