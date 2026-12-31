---
title: "Architecture"
description: "The services of an installation, what each one keeps, and how a build travels through them."
---

An installation has a small number of services with clear roles.
This page describes them, so that you know what to watch, what to back up, and where to add capacity.
For the numbers to watch, see [Monitor an installation](metrics.md).

## Services

```mermaid
flowchart LR
  browser[Browser and CLI] --> proxy[Proxy]
  proxy --> api[API and Studio]
  proxy --> mlflow[MLflow]
  api --> postgres[(PostgreSQL)]
  api --> temporal[Temporal]
  api --> repos[(Git repositories)]
  temporal --> workers[Workers]
  workers --> store[(Snapshot store)]
  workers --> mlflow
  workers --> sources[(Buckets and databases)]
  mlflow --> postgres
  temporal --> postgres
```

| Service | Role | Keeps |
| --- | --- | --- |
| Proxy | Ends TLS and routes requests to the API, MLflow, Temporal, and notebook sessions. Asks the API whether a request to an embedded service is allowed. | TLS certificates |
| API | Serves the Studio, which is the web app, and answers it and the command line. Reads and writes projects, starts runs, and enforces access. | Nothing itself |
| Workers | Run the steps of builds, previews, checks, and notebook sessions in the Python environment of each project. | A cache of Python environments |
| Temporal | Orchestrates runs, retries, approvals, and schedules. | Its state, in PostgreSQL |
| MLflow | Tracks models, their versions, and their metrics. | Its registry in PostgreSQL, and the stored models |
| PostgreSQL | The database of all services. | Projects, runs, pointers, access, and the audit log |

Three places hold the data of projects:

- **The git repositories.** Each project is a repository on the `repos` volume. Every save in the Studio and every `datenstrecke push` is a commit there.
- **The snapshot store.** Each snapshot is a folder with Parquet files and a manifest, on a volume or in a bucket.
- **The data folder.** Uploaded files and the folders of `local` connections, one folder per project, named by its ID.

## The engine and the server

The engine is the part that compiles flows, plans builds, and writes snapshots. It's a Python library with a command line and has no knowledge of the server.
The server adds what a team needs around it: projects with branches, access, runs that survive restarts, schedules, and the Studio.

Because both use the same engine, a build on a laptop and a build on the server give snapshots with the same fingerprints.

## How a build runs

1. A person, a trigger, or the command line asks the API for a build.
1. The API records a run and starts a workflow in Temporal.
1. A worker plans the run: it loads the project at the commit of the run, computes the fingerprint of each step, and compares it with the snapshots that exist. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.
1. For each step that must run, Temporal gives a task to a worker of the pool that the transform names. Steps that don't depend on each other run at the same time.
1. The worker runs the step in a process of its own, inside of a [jail](#the-jail) and in the Python environment that the lockfile of the project describes. It writes the snapshots to the store and runs the checks of the datasets.
1. If the checks pass, the worker writes the datasets that live in a connection there, and the pointers of the environment move to the new snapshots.
1. If a dataset waits for an approval, the workflow waits with it, for as long as it takes.

If a worker stops in the middle of a step, Temporal gives the task to another worker. If two runs need the same snapshot, the second one waits for the first and reuses its result.

## Python environments

A worker installs the environment of a project from its `uv.lock` the first time that it needs it, and keeps it in a cache. The projects of one organization share theirs. Building a package runs its code, so no organization gets what another one has built.
The first task of a project after a change to the lockfile therefore takes longer.
Once a day, it deletes the environments that no branch has any more and that nothing has used for a week. If one is needed again, it's installed again.
Versions are never resolved for a build, so every worker and every laptop runs a transform with the same packages.

A worker resolves versions only when somebody [changes the packages of a project](../concepts/projects.md#change-packages-in-the-studio) in the Studio. That runs `uv` on a worker of the `interactive` pool, which needs access to the package index, such as `https://pypi.org`.
`uv` sees only its own settings, which are the variables that start with `UV_`, and those for proxies and certificates. Set them on the workers, for example `UV_DEFAULT_INDEX` for a mirror. The build of a package runs code of that package with the same variables, so don't put a secret there that such code may not see.

## Pools

A pool is a named group of workers.
Every installation has two: `default` for the steps of builds, and `interactive` for previews, checks, questions about a model, and notebook sessions, so that a long build doesn't block the Studio.
To add capacity, add workers or pools. See [Pools](pools.md).
Whoever waits for a worker comes up in turns, one for each [organization](../manage/organizations.md).

## The jail

A worker holds the secrets of the server, because it writes to the database and opens connections. The code of a project doesn't run as a part of it, but in a jail that nsjail makes for each step, preview, and notebook. The jail has a file system, a network, and processes of its own, and is gone when the code has ended. See [Host several customers](several-customers.md#run-project-code-in-a-jail).

## Related pages

- See [Deploy with Docker Compose](docker-compose.md) or [Deploy on Kubernetes](kubernetes.md) for the services as containers.
- See [Snapshots and builds](../concepts/snapshots.md) for fingerprints and pointers.
