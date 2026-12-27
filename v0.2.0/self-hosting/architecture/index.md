An installation has a small number of services with clear roles. This page describes them, so that you know what to watch, what to back up, and where to add capacity.

## Services

```
flowchart LR
  browser[Browser and CLI] --> proxy[Proxy]
  proxy --> studio[Studio]
  proxy --> api[API]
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
| Proxy | Ends TLS and routes requests to the Studio, the API, MLflow, Temporal, and notebook sessions. Asks the API whether a request to an embedded service is allowed. | TLS certificates |
| Studio | The web app. | Nothing |
| API | Answers the Studio and the command line. Reads and writes projects, starts runs, and enforces access. | Nothing itself |
| Workers | Run the steps of builds, previews, checks, and notebook sessions in the Python environment of each project. | A cache of Python environments |
| Temporal | Orchestrates runs, retries, approvals, and schedules. | Its state, in PostgreSQL |
| MLflow | Tracks models, their versions, and their metrics. | Its registry in PostgreSQL, and the stored models |
| PostgreSQL | The database of all services. | Projects, runs, pointers, access, and the audit log |

Three places hold the data of projects:

- **The git repositories.** Each project is a repository on the `repos` volume. Every save in the Studio and every `datenstrecke push` is a commit there.
- **The snapshot store.** Each snapshot is a folder with Parquet files and a manifest, on a volume or in a bucket.
- **The data folder.** Uploaded files and the folders of `local` connections, one folder per project.

## The engine and the server

The engine is the part that compiles flows, plans builds, and writes snapshots. It's a Python library with a command line and has no knowledge of the server. The server adds what a team needs around it: projects with branches, access, runs that survive restarts, schedules, and the Studio.

Because both use the same engine, a build on a laptop and a build on the server give snapshots with the same fingerprints.

## How a build runs

1. A person, a trigger, or the command line asks the API for a build.
2. The API records a run and starts a workflow in Temporal.
3. A worker plans the run: it loads the project at the commit of the run, computes the fingerprint of each step, and compares it with the snapshots that exist. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.
4. For each step that must run, Temporal gives a task to a worker of the pool that the transform names. Steps that don't depend on each other run at the same time.
5. The worker runs the step in a subprocess, in the Python environment that the lockfile of the project describes. It writes the snapshots to the store and runs the checks of the datasets.
6. If the checks pass, the worker writes the datasets that live in a connection there, and the pointers of the environment move to the new snapshots.
7. If a dataset waits for an approval, the workflow waits with it, for as long as it takes.

If a worker stops in the middle of a step, Temporal gives the task to another worker. If two runs need the same snapshot, the second one waits for the first and reuses its result.

## Python environments

A worker installs the environment of a project from its `uv.lock` the first time that it needs it, and keeps it in a cache. The first task of a project after a change to the lockfile therefore takes longer. A worker never resolves versions, so every worker and every laptop runs a transform with the same packages.

## Pools

A pool is a named group of workers. Every installation has two: `default` for the steps of builds, and `interactive` for previews, checks, and notebook sessions, so that a long build doesn't block the Studio. To add capacity or to isolate projects, add workers or pools. See [Pools](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/pools/index.md>).

## Related pages

- See [Deploy with Docker Compose](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/docker-compose/index.md>) for the services as containers.
- See [Snapshots and builds](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/snapshots/index.md>) for fingerprints and pointers.
