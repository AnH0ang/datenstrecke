---
title: "Pools"
description: "Route transforms to named groups of workers, for bigger machines, or to keep long builds from holding up others."
---

A pool is a named group of workers.
A transform chooses the pool that runs it with its `pool` field. Use pools to give some transforms bigger machines, or to keep long builds from holding up others.

:::warning[Pools don't protect projects from each other]

Every worker can reach the files of every project, whatever pool it serves, and previews, checks, and notebook sessions of all projects run on `interactive`. What keeps projects apart is the [jail](several-customers.md#run-project-code-in-a-jail) around their code, and [organizations](../manage/organizations.md).

:::

![The Pools page with the pools default and interactive, each online with one worker](../images/pools.png)

## Built-in pools

Every installation needs two pools:

| Pool | Runs |
| --- | --- |
| `default` | The steps of builds, unless a transform names another pool. |
| `interactive` | Previews, checks, and notebook sessions. |

The **Pools** page shows each pool with its workers, when each worker was last seen, and how many steps are running.

## Add a pool

A pool has two parts: a name on the instance, and at least one worker that serves the name.

1. In the sidebar of the **Projects** page, click **Pools**.
1. Click **New pool**.
1. Enter a name, such as `highmem`, and a description, such as "64 GB machines for wide joins".
1. Click **Save**.
1. Start a worker for the pool. In a Compose deployment, add a service to a `docker-compose.override.yml` file next to `docker-compose.yml`. An update leaves this file alone:

    ```yaml title="docker-compose.override.yml"
    services:
      worker-highmem:
        extends:
          file: docker-compose.yml
          service: worker
        command: ["python", "manage.py", "worker", "--pool", "highmem"]
    ```

1. Apply the change:

    ```bash
    docker compose up -d
    ```

On Kubernetes, add the pool to `workers` in the values of the Helm chart instead. See [Workers and pools](kubernetes.md#workers-and-pools).

The pool works as soon as a worker with its name is running. The page shows it as online.

A worker on another machine needs the same image and configuration, and must reach PostgreSQL, Temporal, MLflow, the snapshot store, and the git repositories.

## Route a transform to a pool

Set the `pool` field of the transform:

```yaml
join_features:
  type: query
  inputs: {data: customers, activity: activity}
  outputs: {data: features}
  pool: highmem
  ops:
    - join: {with: activity, on: [customer_id], how: left}
```

In the Studio, open **How it runs** in the form of the transform and choose the pool.

If the operator has named the pools of your organization under **Limits**, a build that names another one fails.

The `pool` field isn't part of the fingerprint, so moving a transform to another pool doesn't run it again.
A dataset that is read from a database is read on the `default` pool.

## Add capacity

To run more steps at the same time, start more workers for a pool. In a Compose deployment, scale the service:

```bash
docker compose up -d --scale worker=3
```

## Delete a pool

To delete a pool, click **Delete** on its card. The two built-in pools can't be deleted.
Transforms that name a deleted pool wait until a pool with this name is back.

You need the `pool:write` scope to name and describe pools. The `instance-admin` role has it.

## Related pages

- See [Architecture](architecture.md) for what a worker does.
- See the [transform reference](../reference/transforms.md#common-fields) for the fields that decide how a transform runs.
