---
title: "Shared connections"
description: "Keep a connection with its secrets in one place and let several projects use it. Learn what a project sees of it, and what this doesn't protect."
---

If several projects read from the same database or bucket, each of them needs its address and its password. A new password then has to be entered in every project.
An administrator of the instance can keep such a connection once instead, and say which projects may use it. When the password changes, it changes in one place for all of them.

## Add a shared connection

You need the `instance:admin` scope.

1. On the **Projects** page, click **Shared connections** in the sidebar.
1. Click **Add shared connection**.
1. Enter a name and a description. The projects see both.
1. Under **Who may use it**, select the projects. **Every project** also counts for projects that somebody creates later.
1. On the **prod** tab, choose a type and fill in its fields. On the **Branches** tab, do the same for the branches. For an environment that nobody should reach through this connection, click **Remove this binding**.
1. Click **Save and test**. The test runs in the Python environment of one of the projects, so select at least one before.

All [connection types](../reference/connections.md) can be shared, except for a folder on the server, which belongs to one project.

## Use it in a project

Whoever may change the connections of a project can put a shared one into its settings:

1. In the project, go to **Settings** > **Connections**, and add a connection or edit one.
1. On the **prod** tab, the **Branches** tab, or both, open **Type**, and choose the shared connection under **Kept by an administrator**.
1. Click **Save**.

The project keeps its own name for the connection, and flow files use only that one. So nothing in git says where the credentials come from. A copy of the project works on another server as well, with a connection of the same name there.

## What a project sees

| | In the project |
| --- | --- |
| Name, description, type, and the settings that aren't secret, such as the host and the user | Visible with `connection:read` |
| Secrets | Never shown, also not to the administrator who entered them |
| Shared connections that the project may not use | Not visible. Their names look like names that don't exist. |

What a shared connection has for `prod` is only used by builds of `prod`, and what it has for branches only on branches. A project can't change that. If there is nothing for branches, no branch gets at the data through it.

!!! warning "A project that uses it can get at the secret"

    The workers run the code of a project, and a build needs the password to connect. Somebody who can write Python code in a project (`code:write`) can therefore write a step that reads the secret of a connection that its builds use. Let a project use a connection only if you would give its developers the password.

    Use an account that can do no more than the projects need, such as one that only reads. An account for `prod` and another one for the branches limit what a branch can reach.

## Let projects send a POST

A shared connection to a [web service](../reference/connections.md#rest) sends no `POST` until you turn on **Allow POST** in it. With it, everybody who can build in one of the projects can send any `POST` to the service, with the sign-in of the connection. Turn it on only if the account there may do no harm.

## Take it away

To take a shared connection away from a project, edit it, and clear the project under **Who may use it**. That counts at once, also for running builds, as soon as their next step starts. The secret doesn't become a new one by that. If somebody may have read it, change it in the database.

If a project uses the connection, the Studio says so before it saves. Afterwards, the project shows **Not allowed any more** next to its connection, and builds that need it fail with a message that names it.

When you delete a shared connection, its secrets are deleted too. The projects that used it have no binding there afterwards.

A [copy of a project](../concepts/projects.md#copy-a-project) names the same shared connections, but may use only the ones for **Every project**. For the others, add the copy to the list.

Each change is in the [audit log](../manage/audit-log.md) of the instance.

## Related pages

- See [Connections](../manage/connections.md) for the connections of a project.
- See the [connection reference](../reference/connections.md) for the fields of each type.
- See [Access to the instance](access.md) for who is an administrator.
