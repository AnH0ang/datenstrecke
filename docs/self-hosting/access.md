---
title: "Instance access"
description: "Decide who can create projects and administer the instance, define custom roles, and manage accounts on the command line."
---

Most access is given per project. See [Members and roles](../manage/members.md).
A few permissions belong to the installation as a whole: creating projects, defining roles, naming pools, and administering the instance.
This page is for instance administrators.

## Give access on the instance

1. In the sidebar of the **Projects** page, click **Access**.
1. Click **Add access**.
1. Choose a person or a group, and a role.

A role that you give here counts in every project. Two preset roles are meant for the instance:

| Role | Can |
| --- | --- |
| `project-creator` | Create projects. The creator of a project becomes its `admin`. |
| `instance-admin` | Everything, on the instance and in every project. |

Give `instance-admin` to few people. The first administrator gets it through `DATENSTRECKE_ADMIN_EMAIL`. See [Sign-in](sign-in.md#the-first-administrator).

## Roles

The **Roles** page lists every role with its scopes.

![The Roles page with the preset roles viewer, analyst, developer, operator, and admin, each with its scopes](../images/roles.png)

Preset roles can't be edited. They're written again at each start, so they always match the version that runs.

### Custom roles

To define a role of your own, such as a viewer who also sees rows:

1. On the **Roles** page, click **New role**.
1. Enter a name and a description.
1. Select the scopes of the role.
1. Click **Save role**.

You can give only scopes that you hold yourself. A scope can be a pattern with `*`, such as `dataset:*`.

A custom role is available in every project. A role that somebody still holds can't be deleted.

For the meaning of each scope, see [Scopes](../reference/scopes.md).

## The System page

The **System** page shows the state of the installation: its version, the address of the snapshot store, the number of snapshots and runs, and the space that the snapshots use.

It also links to MLflow, which shows the experiments and the registered models of all projects. To open it, you need the `model:read` scope on the instance.

On the same page, the **Audit log of the instance** section shows the entries of all projects and events that belong to no project, such as sign-ins.

## Manage accounts on the command line

Accounts and groups have no page in the Studio. Manage them with commands of the server:

```bash
docker compose exec web datenstrecke-server user:list
```

On Kubernetes, run the commands in the pod of the web server:

```bash
kubectl --namespace datenstrecke exec -it deployment/datenstrecke-web -- datenstrecke-server user:list
```

### Accounts

| Command | What it does |
| --- | --- |
| `user:list` | Lists the accounts of people with their groups. |
| `user:create ADDRESS [--name NAME]` | Creates an account for an email address. It asks for a password. Leave it empty for a person who signs in through a provider. |
| `user:password ADDRESS` | Asks for a new password and sets it. The sessions of the person end. |
| `user:deactivate ADDRESS` | Switches an account off. Its sessions and tokens end at once, and its roles stay. |
| `user:activate ADDRESS` | Lets the person sign in again, with the roles from before. Tokens don't come back. |

A password needs at least 8 characters, and can't be a common one or similar to the name or the address of the person.
The password of the [first administrator](sign-in.md#the-first-administrator) is set again from `DATENSTRECKE_ADMIN_PASSWORD` at each start, so change it there.

### Groups

| Command | What it does |
| --- | --- |
| `group:list` | Lists the groups with their members. |
| `group:create NAME` | Creates a group. |
| `group:add GROUP ADDRESS` | Adds a person to a group. |
| `group:remove GROUP ADDRESS` | Takes a person out of a group. |
| `group:delete NAME` | Deletes a group with its roles. Its members keep their accounts. |

Groups of an identity provider appear by themselves. When a person signs in through it, the provider decides about all groups of the person, so what you changed with these commands is replaced.

### Roles

`role:grant` gives a role, and `role:revoke` takes it away. Both take the name of the role, and the address of a person or the name of a group:

```bash
docker compose exec web datenstrecke-server role:grant instance-admin you@example.com
docker compose exec web datenstrecke-server role:grant developer data-science --group --project churn --environments dev
```

| Option | Description |
| --- | --- |
| `--group` | The role is for a group. |
| `--project PROJECT` | The role counts in this project only. Without this option, it counts on the instance and in every project. |
| `--environments ENVIRONMENTS` | Where the role counts: `all`, `prod`, or `dev`, which stands for every branch. The default is `all`. |

Use `role:grant` to get back in when nobody has the `instance-admin` role. The last administrator can't be removed: neither the Studio nor a command takes the role away.

These commands write nothing to the audit log. Whoever can run them on the server can do everything.

For all arguments of a command, run `datenstrecke-server help COMMAND`.

## Related pages

- See [Members and roles](../manage/members.md) for access to a single project.
- See [Pools](pools.md) to name and describe pools.
- See [Scopes](../reference/scopes.md) for every scope.
