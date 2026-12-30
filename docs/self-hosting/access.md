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

The person hears about it [by email](../manage/members.md#invite-somebody-without-an-account), and somebody without an account gets an invitation. Without a mail server, you see its link once and [pass it on](../manage/members.md#pass-on-a-link-without-a-mail-server). Leads of projects can't see such links, so they may ask you to invite somebody.

A role that you give here counts in every project. Two preset roles are meant for the instance:

| Role | Can |
| --- | --- |
| `project-creator` | Create projects. The creator of a project becomes its `admin`. If the sign-up is open, everybody who [makes an account](sign-in.md#what-a-new-account-can-do) gets this role. |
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

## Second factors

People who sign in with a password can [set up a second factor](../manage/account.md#sign-in-with-a-second-factor). The **Access** page lists who has one.

If somebody has lost their phone and their recovery codes:

1. Make sure that it's really them who asks, and not somebody who knows their password.
1. On the **Access** page, under **Second factors**, click **Take away** in their row.

Their password alone is then enough to sign in, until they set up a second factor again. The audit log of the instance records who took it away from whom. It also has an entry each time that somebody has entered too many wrong codes, with the operation `second_factor_block`.

You can't take away your own there. Turn it off on the **Account** page, which asks for a code.

If the only administrator is locked out, take it away on the server:

```bash
docker compose exec api python manage.py second_factor_remove you@example.com
```

## The System page

The **System** page shows the state of the installation: its version, the address of the snapshot store, the number of snapshots and runs, and the space that the snapshots use.
When a newer version is out, a notice at the top links to what's new in it and to [how to update](docker-compose.md#update). To turn it off, see [What is sent to others](configuration.md#what-is-sent-to-others).

It also links to the embedded services, which the proxy serves after it asked the API for your access:

| Link | Opens |
| --- | --- |
| **MLflow** | The experiments and the registered models of all projects. |
| **Temporal** | The workflows and schedules behind runs and triggers. Use it to look into a run that is stuck. |
| **Django admin** | The back office for accounts and groups. It needs [an account of its own](#the-django-admin). |

On the same page, the **Audit log of the instance** section shows the entries of all projects and events that belong to no project, such as sign-ins.

### The Django admin

No role opens the Django admin, not even `instance-admin`. It's for Django superusers, which you create on the server:

```bash
docker compose exec api python manage.py createsuperuser
```

If a superuser has a [second factor](#second-factors), the Django admin refuses their password. They sign in to the Studio first, and then open the Django admin.

Use it to change or deactivate accounts. Roles, role bindings, and the audit log are read-only there. Change them in the Studio, which checks what you may grant and writes each change to the audit log.

## Related pages

- See [Members and roles](../manage/members.md) for access to a single project.
- See [Pools](pools.md) to name and describe pools.
- See [Scopes](../reference/scopes.md) for every scope.
