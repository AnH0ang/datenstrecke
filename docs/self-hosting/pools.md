---
title: "Pools"
description: "Route transforms to named groups of workers, for example to machines with more memory."
---

A pool is a named group of workers.
A transform chooses the pool that runs it with its `pool` field. Use pools to give some transforms bigger machines, or to keep long builds of one project from holding up the others.

![The Pools page with one card for each pool: its name, whether it's online, and its workers](../images/pools.png)

## The default pool

Every installation has the pool `default`. Its workers plan all builds, and run the steps of builds unless a transform names another pool. They also send notifications and delete old snapshots, so every installation needs at least one of them.

Previews, checks, and notebook sessions don't run in a pool. They have a service of their own, the [runtime](architecture.md#services).

The **Pools** page shows each pool with the workers that were seen in the last minute, and how many steps are running.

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
        command: ["queue:work", "--queue=highmem", "--concurrency=1"]
    ```

1. Apply the change:

    ```bash
    docker compose up -d
    ```

On Kubernetes, add the pool to `workers` in the values of the Helm chart instead. See [Workers and pools](kubernetes.md#workers-and-pools).

The pool works as soon as a worker with its name is running. The page shows it as online.

The command of a worker takes two options:

| Option | Default | Description |
| --- | --- | --- |
| `--queue POOLS` | `default` | The pools that the worker serves, separated by commas. It takes the steps of the first one first. |
| `--concurrency COUNT` | `1` | How many steps the worker runs at the same time. The `worker` service of `docker-compose.yml` runs 4. |

A worker on another machine needs the same image and configuration. It must reach PostgreSQL, Redis, and MLflow, and it needs the same volumes or shared folders with the git repositories, the data folder, and the snapshots.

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

The `pool` field isn't part of the fingerprint, so moving a transform to another pool doesn't run it again.
A dataset that is read from a database is read on the `default` pool.

## Add capacity

To run more steps at the same time, start more workers for a pool. In a Compose deployment, scale the service:

```bash
docker compose up -d --scale worker=3
```

You can also raise `--concurrency`. The steps of a worker share its memory, so give it enough for the biggest ones together.

## Delete a pool

To delete a pool, click **Delete** on its card, and stop its workers. The `default` pool can't be deleted.
Transforms that name a pool without a worker wait until one is running.

You need the `pool:write` scope to name and describe pools. The `instance-admin` role has it.

## Related pages

- See [Architecture](architecture.md) for what a worker does.
- See the [transform reference](../reference/transforms.md#common-fields) for the fields that decide how a transform runs.
