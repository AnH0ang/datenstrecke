---
title: "Deploy with Docker Compose"
description: "Run datenstrecke on one server with Docker Compose: the Studio, the API, a worker, and the services that they need."
---

datenstrecke runs as a set of containers on one host.
One Compose file starts the Studio, the API, a worker, PostgreSQL, Redis, MLflow, and a proxy that gets a TLS certificate for your hostname.

!!! warning

    The containers `worker` and `runtime` run the Python code of projects. Whoever can write code in a project can do what these containers can do. All projects share the `runtime` container, so give projects that must not trust each other an installation of their own.

## Before you begin

Make sure that you have the following:

- A server with [Docker](https://docs.docker.com/engine/install/) and Docker Compose 5.3 or newer, which `docker compose version` shows
- A hostname that points to the server, such as `datenstrecke.example.com`
- Ports 80 and 443 of the server reachable from the internet, so that the proxy can get a certificate
- Optional: An identity provider that speaks OpenID Connect, or an application at Google, GitHub, or GitLab

## Configure the installation

You need two files: the Compose file of a release, and a `.env` file with your values.

1. On the server, create a folder for the installation and go to it:

    ```bash
    mkdir datenstrecke && cd datenstrecke
    ```

    Docker Compose names the volumes after this folder, so keep its name.

1. Download the Compose file of the newest release:

    ```bash
    curl -fLO https://github.com/AnH0ang/datenstrecke/releases/latest/download/docker-compose.yml
    ```

1. Write a `.env` file with random secrets. Replace the hostname and the email address of the first administrator with your own:

    ```bash
    cat > .env <<EOF
    DATENSTRECKE_HOST=datenstrecke.example.com
    DATENSTRECKE_ADMIN_EMAIL=you@example.com
    DATENSTRECKE_ADMIN_PASSWORD=$(openssl rand -hex 24)
    DATENSTRECKE_PASSWORD_SIGN_IN=true
    APP_KEY=base64:$(openssl rand -base64 32)
    POSTGRES_PASSWORD=$(openssl rand -hex 24)
    EOF
    chmod 600 .env
    ```

    If you choose the password of PostgreSQL yourself, use only letters and digits, because it becomes part of a URL.

1. Choose how people sign in. With the values above, the first administrator signs in with the password from `.env`. For an identity provider, set the `OIDC_` variables and turn password sign-in off. For Google, GitHub, or GitLab, set their client ID and secret. See [Sign-in](sign-in.md).

Keep your values in `.env` and out of `docker-compose.yml`, because an update replaces that file. For every variable, see [Configuration](configuration.md).

!!! warning

    `APP_KEY` encrypts sessions, and the secrets of connections, language models, channels, and git remotes. Without it, the secrets can't be read. Back the `.env` file up apart from the database.

## Start the stack

1. Pull the images and start the containers:

    ```bash
    docker compose up -d
    ```

1. Wait until the service `web` is healthy:

    ```bash
    docker compose ps
    ```

1. Open `https://datenstrecke.example.com` in a browser and sign in.

The image is built for `linux/amd64` and `linux/arm64`. The Compose file names the image of its own release, so the installation stays on that release until you [update](#update) it.

The first start creates the databases, runs the migrations, and writes the preset roles and the `default` pool. With password sign-in, it also creates the first administrator.

The first check, preview, or build of a project installs the Python environment of the project, which can take some minutes. To install the one of new and example projects ahead of time, run the following command:

```bash
docker compose exec runtime datenstrecke-server environments:warm
```

## What runs

| Service | Role |
| --- | --- |
| `proxy` | Caddy. It ends TLS and routes requests. It's the only service that publishes ports. |
| `web` | The server. It answers the API and serves the Studio. |
| `runtime` | Runs previews, checks, queries, flow tests, and notebook sessions, so that the code of projects never runs next to the API. |
| `worker` | A worker of the `default` pool. It plans builds and runs their steps. It also sends notifications, pushes to git hosts, and deletes old snapshots. |
| `scheduler` | Starts the builds of [triggers](../operate/triggers.md), and the deletion of old snapshots every night. |
| `migrate` | A one-off job at each start. It applies the database migrations and writes the preset roles, the `default` pool, and the first administrator. |
| `postgres` | PostgreSQL. It holds the state of datenstrecke and of MLflow in separate databases. |
| `redis` | Redis. It holds the queue of the workers, a cache, and locks. |
| `mlflow` | MLflow, which tracks models and their versions. |

`web`, `runtime`, `worker`, `scheduler`, and `migrate` are the same program, `datenstrecke-server`, with different commands. To follow their logs, run `docker compose logs -f web runtime worker scheduler`.

For how the services work together, see [Architecture](architecture.md).

## Addresses

The proxy serves everything under one hostname:

| Address | What it is | Who can open it |
| --- | --- | --- |
| `/` | The Studio | Everybody. Without a session, it shows the sign-in page. |
| `/api/v1/` | The [HTTP API](../reference/http-api.md) | People with a session, and programs with a token |
| `/notebooks/` | The notebook sessions, which the Studio shows in its pages | The person who started the session |
| `/mlflow/` | MLflow, with the models of all projects | People with the scope `model:read` on the instance, such as instance administrators |
| `/up` | A health check. It answers with the status code 200 when the server runs. | Everybody |

The proxy asks the API before each request to MLflow and to a notebook session, so these services aren't reachable without a session.

## Keep the snapshots in a bucket

By default, snapshots are files in a Docker volume.
To keep them in object storage instead, set `DATENSTRECKE_STORE` to the address of a bucket before the first build:

```bash title=".env"
DATENSTRECKE_STORE=s3://acme-datenstrecke/store
```

An address starts with `s3://` for Amazon S3, `gs://` for Google Cloud Storage, or `az://` for Azure Blob Storage.

The server finds its credentials in the metadata service of the cloud, such as the role of the machine, or in the usual environment variables, such as `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.
Put the variables into `.env`. For Amazon S3, always set `AWS_REGION` if the bucket isn't in `us-east-1`:

```bash title=".env"
AWS_REGION=eu-central-1
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

For another store that speaks S3, also set `AWS_ENDPOINT_URL` to its address.

## Back up

Back up the following Docker volumes:

| Volume | Holds |
| --- | --- |
| `pgdata` | The databases: projects, runs, access, and the registry of MLflow. |
| `repos` | The git repositories of the projects. |
| `store` | The snapshots, unless `DATENSTRECKE_STORE` points to a bucket. |
| `data` | Uploaded files and the folders of `local` connections. |
| `mlartifacts` | The stored models. |

Also back up the `.env` file, in a different place than the volumes.

The other volumes need no backup: `redis` holds the queue of steps that wait for a worker, `uv-cache` the Python environments, and `caddy` the TLS certificates.

## Update

1. In the folder of the installation, download the Compose file of the new [release](https://github.com/AnH0ang/datenstrecke/releases). Replace `VERSION` with its tag, such as `v1.2.3`:

    ```bash
    curl -fLO https://github.com/AnH0ang/datenstrecke/releases/download/VERSION/docker-compose.yml
    ```

1. Pull the new images, restart the containers that changed, and remove those that the new Compose file doesn't have:

    ```bash
    docker compose up -d --remove-orphans
    ```

The `migrate` job applies all database migrations that are missing before the other containers start.
A worker gets 40 seconds to finish the steps that it runs. A step that takes longer is stopped, and starts again on the new worker, so a run goes on after an update.
Notebook sessions end, and their changes are saved to the branch as if somebody had stopped them.

### Replace an installation of v0.3.0 or older

The server can't read the database of v0.3.0 and older releases. After an update in place, the Studio shows no projects.

If you create a project with the key of an old one on the old volumes, the repository and the files of the old one get another name. They end in the time at which that happened, such as `shop.1798490000.git`, and nothing is deleted.

Set up a new installation beside the old one, and move the projects through git:

1. In the old Studio, [connect each project to a repository on a git host](../operate/publish.md#mirror-the-project-to-a-git-host), and click **Push now**.
1. In the folder of the old installation, stop the containers. The volumes stay:

    ```bash
    docker compose down
    ```

1. [Configure](#configure-the-installation) and [start](#start-the-stack) the new installation in another folder, so that it gets volumes of its own.
1. Create each project from **Git repository**. Then set up its connections, members, tokens, and notification channels again, and copy uploaded files over.

## Change the services

To change a service or to add one, write a `docker-compose.override.yml` file next to `docker-compose.yml`. Docker Compose reads both files, and an update leaves yours alone. For an example, see [Add a pool](pools.md#add-a-pool).

## Run a command of the server

`datenstrecke-server` also has commands for accounts, groups, and roles. Run them in the container of `web`:

```bash
docker compose exec web datenstrecke-server list
```

See [Manage accounts on the command line](access.md#manage-accounts-on-the-command-line).

## Related pages

- See [Configuration](configuration.md) for every environment variable.
- See [Sign-in](sign-in.md) to connect an identity provider.
- See [Instance access](access.md) to let other people create projects.
