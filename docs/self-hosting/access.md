---
title: "Instance access"
description: "Decide who can create projects and administer the instance, and define custom roles."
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

It also links to the embedded services, which the proxy serves after it asked the API for your access:

| Link | Opens |
| --- | --- |
| **MLflow** | The experiments and the registered models of all projects. |
| **Temporal** | The workflows and schedules behind runs and triggers. Use it to look into a run that is stuck. |

On the same page, the **Audit log of the instance** section shows the entries of all projects and events that belong to no project, such as sign-ins.

## Accounts on the command line

For what the Studio has no page for, run a command on the server:

| Command | What it does |
| --- | --- |
| `users create-admin --email you@example.com` | Creates an administrator of the instance and asks for the password. If the account exists, it gets the `instance-admin` role and the new password. |
| `users deactivate ben@example.com` | Switches an account off. Its sessions and tokens stop working at once. Its roles stay. |
| `users activate ben@example.com` | Switches the account on again. |

For example, with Docker Compose:

```bash
docker compose exec api datenstrecke-server users deactivate ben@example.com
```

## Related pages

- See [Members and roles](../manage/members.md) for access to a single project.
- See [Pools](pools.md) to name and describe pools.
- See [Scopes](../reference/scopes.md) for every scope.
