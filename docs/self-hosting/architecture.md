---
title: "Architecture"
description: "The services of an installation, what each one keeps, and how a build travels through them."
---

An installation has a small number of services with clear roles.
This page describes them, so that you know what to watch, what to back up, and where to add capacity.

## Services

```mermaid
flowchart LR
  browser[Browser and CLI] --> proxy[Proxy]
  proxy --> web[Web server]
  proxy --> mlflow[MLflow]
  web --> runtime[Runtime]
  web --> redis[(Redis)]
  web --> postgres[(PostgreSQL)]
  web --> repos[(Git repositories)]
  scheduler[Scheduler] --> redis
  redis --> workers[Workers]
  workers --> store[(Snapshot store)]
  workers --> mlflow
  workers --> sources[(Buckets and databases)]
  mlflow --> postgres
```

| Service | Role | Keeps |
| --- | --- | --- |
| Proxy | Ends TLS and routes requests to the web server, MLflow, and notebook sessions. Asks the web server whether a request to MLflow or to a notebook is allowed. | TLS certificates |
| Web server | Serves the Studio, which is the web app, and the API for it and for the command line. Reads and writes projects, starts runs, and enforces access. | Nothing itself |
| Runtime | Answers what somebody waits for: previews, checks, plans, queries, flow tests, and questions about a model. Runs the notebook sessions. | A cache of Python environments, and the files of open notebook sessions |
| Workers | Plan builds and run their steps. Also send notifications, push to git hosts, and delete old snapshots. | A cache of Python environments |
| Scheduler | Starts the builds of triggers each minute, and the deletion of old snapshots every night. | Nothing |
| PostgreSQL | The database of the server and of MLflow. | Projects, runs, pointers, access, sessions, and the audit log |
| Redis | The queue between the web server and the workers. Also a cache, and the locks that keep two builds from doing the same work. | The steps that wait for a worker |
| MLflow | Tracks models, their versions, and their metrics. | Its registry in PostgreSQL, and the stored models |

The web server, the runtime, the workers, and the scheduler are one program, `datenstrecke-server`. It's written in Rust and holds the engine and the Studio. Each service starts it with another command.

Three places hold the data of projects:

- **The git repositories.** Each project is a repository on the `repos` volume. Every save in the Studio and every `datenstrecke push` is a commit there.
- **The snapshot store.** Each snapshot is a folder with Parquet files and a manifest, on a volume or in a bucket.
- **The data folder.** Uploaded files and the folders of `local` connections, one folder per project.

## The engine and the server

The engine is the part that compiles flows, plans builds, and writes snapshots. It's a library in Rust, built on [Polars](https://pola.rs), and has no knowledge of the server.
The server adds what a team needs around it: projects with branches, access, runs that survive restarts, schedules, and the Studio.

The command line contains the same engine, so a flow gives the same rows on a laptop and on the server.

## How a build runs

1. A person, a trigger, or the command line asks for a build.
1. The server checks that the project has no errors, records a run in PostgreSQL, and puts a job into the queue.
1. A worker of the `default` pool plans the run: it loads the project at the commit of the run, computes the fingerprint of each step, and compares it with the snapshots that exist. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.
1. Each step whose inputs are ready becomes a job in the queue of the pool that its transform names. Steps that don't depend on each other run at the same time.
1. A worker of the pool takes the job and runs the step. It writes the snapshots to the store and runs the checks of the datasets.
1. If the checks pass, the worker writes the datasets that live in a connection there, and the pointers of the environment move to the new snapshots. Then the steps that waited for them go into the queue.
1. If a dataset waits for an approval, the run waits with it, for as long as it takes. Meanwhile, it occupies no worker.

If a worker stops in the middle of a step, another worker starts the step again after about a minute. If two runs need the same snapshot, the second one waits for the first and reuses its result.

## Where Python runs

The engine computes ops, SQL, checks, and statistics itself. It starts a Python process for the following:

- The code of `python` transforms
- Training, scoring, and measuring a model, and questions about one
- Notebooks
- The [connections whose driver is written in Python](../reference/connections.md#types-that-need-python), such as Snowflake

A Python process gets its rows from the engine over HTTP, on the same machine, and sends its results back the same way. It doesn't open the store.
The engine keeps up to two processes per project, so that scikit-learn, LightGBM, and MLflow are imported only once. A process ends when it has used more than 1.5 GB of memory, when a step has left something behind in it, or when nobody has used the project for 10 minutes.
It also doesn't see the environment variables of the server, which hold secrets such as `APP_KEY`.

## Python environments

The runtime and each worker install the environment of a project from its `uv.lock` the first time that they need it, and keep it in a cache.
The first task of a project after a change to the lockfile therefore takes longer. Projects with the same lockfile share one environment.

The server never resolves versions, so every worker and every laptop runs a transform with the same packages. Two things come from the server and not from the lockfile:

- **The `datenstrecke` package.** It always has the version of the server.
- **Python itself.** The image has Python 3.14, and doesn't download another version. A project whose `requires-python` excludes it can't be built.

## Pools

A pool is a named group of workers.
Every installation has the pool `default`. To add capacity or to run some transforms on bigger machines, add workers or pools. See [Pools](pools.md).

Previews, checks, and notebooks don't run in a pool but in the runtime, so a long build doesn't block the Studio.
The runtime answers up to eight questions at the same time and lets others wait. A question that takes longer than two minutes is stopped. To change these numbers, see [Configuration](configuration.md#limits).

## Related pages

- See [Deploy with Docker Compose](docker-compose.md) or [Deploy on Kubernetes](kubernetes.md) for the services as containers.
- See [Snapshots and builds](../concepts/snapshots.md) for fingerprints and pointers.
