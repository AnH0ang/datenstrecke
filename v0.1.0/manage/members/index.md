Access to a project is given through roles. A role is a named set of scopes, and a binding gives a role to a person, a group, or a service account. A binding applies to all environments, to `prod` only, or to branches only, which lets you separate the people who build from the people who publish.

[![The Members settings page with one member who holds the admin role in all environments, and the service accounts of the project](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/members.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/members.png>)

## Add a member

1. Go to **Settings** \> **Members**.
2. Click **Add member**.
3. Under **Who**, choose **Person**, **Group**, or **Service account**, and pick one.

   To add a person who hasn't signed in yet, enter their email address. Where people sign up with a password, they need to sign up first.
4. Choose a role.
5. Under **Environments**, choose **All**, **prod**, or **Branches**.
6. Click **Add**.

[![The Add a member dialog with the choice between person, group, and service account, a role, and the environments](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/member-add.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/member-add.png>)

The binding takes effect at once. A member can hold several roles, and their scopes add up. You can give only scopes that you hold yourself.

To see what a member can do in total, including roles from groups and from the instance, click **Scopes** in their row. To take a role away, click **Remove**.

## Preset roles

Every installation comes with the following roles for projects:

| Role | For people who | Can |
| --- | --- | --- |
| `viewer` | Follow a project | See flows, runs, schemas, statistics, and models. Can't see rows or secrets. |
| `analyst` | Build flows without code | Everything that a viewer can, plus edit YAML files on branches, start and cancel builds, and see rows. |
| `developer` | Write code as well | Everything that an analyst can, plus write the code of `python` transforms, commit Python files and dependencies, open notebooks, and export snapshots. |
| `operator` | Keep `prod` healthy | Everything that a viewer can, plus publish, start and cancel builds, approve snapshots, promote models, pause triggers, and see rows. |
| `admin` | Own a project | Every scope of a project, including connections, members, tokens, and the audit log. |

For the scopes of each role, see [Scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/scopes/index.md>). An instance administrator can add [custom roles](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/access/index.md#custom-roles>).

## Separate building from publishing

Because a binding can be limited to environments, you can set up a four-eyes rule:

| Member | Role | Environments |
| --- | --- | --- |
| The data scientists | `developer` | **Branches** |
| The data scientists | `viewer` | **prod** |
| The platform team | `operator` | **All** |

A data scientist then builds anything on a branch, and somebody else publishes it.

## Groups

If your installation signs people in through an identity provider, their groups come from there. A binding for a group applies to everybody in it, so you manage access where you manage your teams. See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/sign-in/index.md>).

## Service accounts

A service account is a member that isn't a person. Use one for CI and for other systems that push files or start builds.

1. On the **Members** page, under **Service accounts**, enter a name, such as `ci`, and click **Add**.
2. Click **Add member**, choose **Service account**, and give the account a role.
3. In the row of the account, click **New token**.

Every project has a built-in service account named `trigger`, which runs the [triggers](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/triggers/index.md>).

Deleting a service account removes its roles, and its tokens stop working at once.

## Related pages

- See [Tokens](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/tokens/index.md>) for personal tokens and how to use a token.
- See [Scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/scopes/index.md>) for the meaning of every scope.
- See [Instance access](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/access/index.md>) for roles that apply to every project.
