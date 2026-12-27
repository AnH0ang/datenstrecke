Most access is given per project. See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/members/index.md>). A few permissions belong to the installation as a whole: creating projects, defining roles, naming pools, and administering the instance. This page is for instance administrators.

## Give access on the instance

1. In the sidebar of the **Projects** page, click **Access**.
2. Click **Add access**.
3. Choose a person or a group, and a role.

A role that you give here counts in every project. Two preset roles are meant for the instance:

| Role | Can |
| --- | --- |
| `project-creator` | Create projects. The creator of a project becomes its `admin`. |
| `instance-admin` | Everything, on the instance and in every project. |

Give `instance-admin` to few people. The first administrator gets it through `DATENSTRECKE_ADMIN_EMAIL`. See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/sign-in/index.md#the-first-administrator>).

## Roles

The **Roles** page lists every role with its scopes.

[![The Roles page with the preset roles viewer, analyst, developer, operator, and admin, each with its scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/roles.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/roles.png>)

Preset roles can't be edited. They're written again at each start, so they always match the version that runs.

### Custom roles

To define a role of your own, such as a viewer who also sees rows:

1. On the **Roles** page, click **New role**.
2. Enter a name and a description.
3. Select the scopes of the role.
4. Click **Save role**.

You can give only scopes that you hold yourself. A scope can be a pattern with `*`, such as `dataset:*`.

A custom role is available in every project. A role that somebody still holds can't be deleted.

For the meaning of each scope, see [Scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/scopes/index.md>).

## The System page

The **System** page shows the state of the installation: its version, the address of the snapshot store, the number of snapshots and runs, and the space that the snapshots use.

It also links to the embedded services, which the proxy serves after it asked the API for your access:

| Link | Opens |
| --- | --- |
| **MLflow** | The experiments and the registered models of all projects. |
| **Temporal** | The workflows and schedules behind runs and triggers. Use it to look into a run that is stuck. |
| **Django admin** | The back office for accounts and groups. It needs [an account of its own](<#the-django-admin>). |

On the same page, the **Audit log of the instance** section shows the entries of all projects and events that belong to no project, such as sign-ins.

### The Django admin

No role opens the Django admin, not even `instance-admin`. It's for Django superusers, which you create on the server:

```bash
docker compose exec api python manage.py createsuperuser
```

Use it to change or deactivate accounts. Roles, role bindings, and the audit log are read-only there. Change them in the Studio, which checks what you may grant and writes each change to the audit log.

## Related pages

- See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/members/index.md>) for access to a single project.
- See [Pools](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/pools/index.md>) to name and describe pools.
- See [Scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/scopes/index.md>) for every scope.
