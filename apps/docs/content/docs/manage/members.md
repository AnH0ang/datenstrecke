---
title: "Members and roles"
description: "Give people, groups, and service accounts a role in a project, for all environments, for prod, or for branches."
---

Access to a project is given through roles.
A role is a named set of scopes, and a binding gives a role to a person, a group, or a service account.
A binding applies to all environments, to `prod` only, or to branches only, which lets you separate the people who build from the people who publish.

![The Members settings page with one member who holds the admin role in all environments, and the service accounts of the project](../images/members.png)

## Add a member

1. Go to **Settings** > **Members**.
1. Click **Add member**.
1. Under **Who**, choose **Person**, **Group**, or **Service account**, and pick one.

    The list shows the people and groups that already have a role in the project, and those of its [organization](organizations.md) if you belong to it as a whole. To add somebody else, enter their email address, or the name of the group. An administrator of the instance can pick from all accounts and groups.

    A person doesn't need an account yet. See [Invite somebody without an account](#invite-somebody-without-an-account).

1. Choose a role.
1. Under **Environments**, choose **All**, **prod**, or **Branches**.
1. Click **Add**.

![The Add a member dialog with the choice between person, group, and service account, a role, and the environments](../images/member-add.png)

The binding takes effect at once. A member can hold several roles, and their scopes add up.
You can give only scopes that you hold yourself, in the environments where you hold them. With a [token](tokens.md), you can give only what the token holds as well.

If the installation has a [mail server](../self-hosting/configuration.md#email), a person gets an email that says who gave them which role, with a link to the project.

To see what a member can do in total, including roles from groups and from the instance, open the menu at the end of their row and click **Scopes**.
To take a role away, click **Remove** in the same menu.

## Invite somebody without an account

Add the person by their email address, like any other member. How they come in depends on how people sign in:

| Sign-in | What the person gets |
| --- | --- |
| With a password | An invitation: a link with which they choose a password. That makes their account and signs them in. |
| Only through an identity provider, Google, GitHub, or GitLab | An email with a link to the project. They sign in as usual, with the address that you entered. |

Until then, the list shows **Has not signed in yet** below their address.

The link of an invitation works once, for 7 days. It stops working when you take the role away.
If it expired or got lost, open the menu at the end of the row and click **Invite again**. The person gets a new link, and yours from before stops working.

You need to be signed in to the Studio for this. A [token](tokens.md) can give a role to people who have an account, but it can't add anybody who still has to make one. The account would outlive the token. Only if the identity provider of your company is the one way to sign in, a token can add new people too, because the provider decides who comes in.

### Pass on a link without a mail server

Without a mail server, or if the email couldn't be sent, only an administrator of the instance can pass the link on. If you aren't one, give the role as usual, and then ask an administrator to do the following:

1. Go to **Settings** > **Members** of the project.
1. Open the menu at the end of the person's row, and click **Invite again**.
1. Copy the link, which the Studio shows once, and send it to the person.

:::warning

Whoever opens the link gets the account, with every role that the person gets later. Send it only to the person themselves. The [audit log](audit-log.md) records who was invited, and that a link was shown.

:::

## Preset roles

Every installation comes with the following roles for projects:

| Role | For people who | Can |
| --- | --- | --- |
| `viewer` | Follow a project | See flows, runs, schemas, statistics, and models. Can't see rows or secrets. |
| `analyst` | Build flows without code | Everything that a viewer can, plus edit YAML files on branches, start and cancel builds, and see rows. |
| `developer` | Write code as well | Everything that an analyst can, plus write the code of `python` transforms, commit Python files and dependencies, open notebooks, and export snapshots. |
| `operator` | Keep `prod` healthy | Everything that a viewer can, plus publish, start and cancel builds, approve snapshots, promote models, pause triggers and make their addresses, and see rows. |
| `admin` | Own a project | Every scope of a project, including connections, members, tokens, and the audit log. |

For the scopes of each role, see [Scopes](../reference/scopes.md). An instance administrator can add [custom roles](../self-hosting/access.md#custom-roles).

## Separate building from publishing

Because a binding can be limited to environments, you can set up a four-eyes rule:

| Member | Role | Environments |
| --- | --- | --- |
| The data scientists | `developer` | **Branches** |
| The data scientists | `viewer` | **prod** |
| The platform team | `operator` | **All** |

A data scientist then builds anything on a branch, and somebody else publishes it.

## Groups

If your installation signs people in through an identity provider, their groups come from there.
A binding for a group applies to everybody in it, so you manage access where you manage your teams. See [Sign-in](../self-hosting/sign-in.md).

## Service accounts

A service account is a member that isn't a person. Use one for CI and for other systems that push files or start builds.

1. On the **Members** page, under **Service accounts**, enter a name, such as `ci`, and click **Add**.
1. Click **Add member**, choose **Service account**, and give the account a role.
1. In the row of the account, click **New token**.

Whoever makes a token stands behind what the account does with it. If the project [asks for a second person](../operate/publish.md#ask-for-a-second-person), that's the person who can't approve it.

Every project has a built-in service account named `trigger`, which runs the [triggers](../operate/triggers.md).

Deleting a service account removes its roles, and its tokens stop working at once.

## Related pages

- See [Tokens](tokens.md) for personal tokens and how to use a token.
- See [Scopes](../reference/scopes.md) for the meaning of every scope.
- See [Instance access](../self-hosting/access.md) for roles that apply to every project.
