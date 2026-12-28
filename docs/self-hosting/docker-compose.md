---
title: "Deploy with Docker Compose"
description: "Run datenstrecke on one server with Docker Compose: the Studio, the API, the workers, and the services that they need."
---

datenstrecke runs as a set of containers on one host.
One Compose file starts the Studio, the API, two workers, PostgreSQL, Temporal, MLflow, and a proxy that gets a TLS certificate for your hostname.

!!! warning

    A worker runs the Python code of projects. Whoever can write code in a project can do what its worker can do. Give projects that must not trust each other their own [pools](pools.md) on their own machines.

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
    DATENSTRECKE_SECRET_KEY=$(openssl rand -hex 24)
    POSTGRES_PASSWORD=$(openssl rand -hex 24)
    EOF
    chmod 600 .env
    ```

    If you choose the password of PostgreSQL yourself, use only letters and digits, because it becomes part of a URL.

1. Choose how people sign in. With the values above, the first administrator signs in with the password from `.env`. For an identity provider, set the `OIDC_` variables and turn password sign-in off. For Google, GitHub, or GitLab, set their client ID and secret. See [Sign-in](sign-in.md).

Keep your values in `.env` and out of `docker-compose.yml`, because an update replaces that file. For every variable, see [Configuration](configuration.md).

!!! warning

    `DATENSTRECKE_SECRET_KEY` encrypts the secrets of connections and channels. Without it, the secrets can't be read. Back the `.env` file up apart from the database.

## Start the stack

1. Pull the images and start the containers:

    ```bash
    docker compose up -d
    ```

1. Wait until the API is healthy:

    ```bash
    docker compose ps
    ```

1. Open `https://datenstrecke.example.com` in a browser and sign in.

The images are built for `linux/amd64` and `linux/arm64`. The Compose file names the images of its own release, so the installation stays on that release until you [update](#update) it.

The first start creates the databases, runs the migrations, writes the preset roles and pools, and gives the first administrator the `instance-admin` role.

## What runs

| Service | Role |
| --- | --- |
| `proxy` | Caddy. It ends TLS and routes requests. It's the only service that publishes ports. |
| `api` | The server. It answers the API and serves the Studio. |
| `worker` | A worker of the `default` pool. It runs the steps of builds. |
| `worker-interactive` | A worker of the `interactive` pool. It runs previews, checks, and notebook sessions. |
| `postgres` | PostgreSQL. It holds the state of datenstrecke, Temporal, and MLflow in separate databases. |
| `temporal`, `temporal-ui` | Temporal, which orchestrates runs and schedules, and its web interface. |
| `mlflow` | MLflow, which tracks models and their versions. |
| `migrate` | A one-off job at each start. It creates the namespace of Temporal, applies the database migrations, and writes the preset roles and pools. |

The API and the workers log one JSON object per line. To follow them, run `docker compose logs -f api worker worker-interactive`.

For how the services work together, see [Architecture](architecture.md).

## Addresses

The proxy serves everything under one hostname:

| Address | What it is | Who can open it |
| --- | --- | --- |
| `/` | The Studio | Everybody who can sign in |
| `/api/v1/schema/openapi.yaml` | The schema of the API | Everybody who can sign in |
| `/mlflow/` | MLflow | People who can read a project |
| `/temporal/` | The Temporal web interface | Instance administrators |

The proxy asks the API before each request to MLflow, Temporal, and notebook sessions, so these services aren't reachable without a session.

## Keep the snapshots in a bucket

By default, snapshots are files in a Docker volume.
To keep them in object storage instead, set `DATENSTRECKE_STORE` to an fsspec URL before the first build:

```bash title=".env"
DATENSTRECKE_STORE=s3://acme-datenstrecke/store
```

The API and the workers read and write the store with the credentials that their containers find, such as the role of the machine that they run on.
The projects read it as well, so each one needs the [package for its kind of storage](../reference/connections.md#azure). New projects have it.

## Back up

Back up the following Docker volumes:

| Volume | Holds |
| --- | --- |
| `pgdata` | The databases: projects, runs, access, the state of Temporal, and the registry of MLflow. |
| `repos` | The git repositories of the projects. |
| `store` | The snapshots, unless `DATENSTRECKE_STORE` points to a bucket. |
| `data` | Uploaded files and the folders of `local` connections. |
| `mlartifacts` | The stored models. |

Also back up the `.env` file, in a different place than the volumes.

## Update

Update one release after another. Temporal supports an upgrade only from one minor version to the next, and a release can bring a new one.

1. In the folder of the installation, download the Compose file of the next [release](https://github.com/AnH0ang/datenstrecke/releases). Replace `VERSION` with its tag, such as `v1.2.3`:

    ```bash
    curl -fLO https://github.com/AnH0ang/datenstrecke/releases/download/VERSION/docker-compose.yml
    ```

1. Pull the new images, restart the containers that changed, and remove those that the new Compose file no longer has:

    ```bash
    docker compose up -d --remove-orphans
    ```

Before a new version of Temporal starts, a step of the `temporal` service updates its tables. The `migrate` job applies database migrations before the API and the workers start. Workers get 40 seconds to hand over what they're doing before they stop, and a run goes on after its worker restarts.

### Update from v0.3.0 or earlier

The server of later versions is built on Litestar instead of Django. The update keeps the projects, the runs, the accounts with their passwords, the tokens, and the stored secrets. Note the following:

- **Update to v0.3.0 first.** The migration takes over a database of v0.3.0 only, and stops with a message at an older one.
- **Back up the database.** The migration removes the tables that only Django used, so you can't go back to v0.3.0 without the backup:

    ```bash
    docker compose exec -T postgres pg_dump -U postgres -Fc datenstrecke > datenstrecke.dump
    ```

- **Everybody signs in again**, because the sessions of Django end.
- **The Django admin at `/admin/` is gone.** Use the [commands for accounts](access.md#accounts-on-the-command-line) instead.
- **Workers of your own pools need the new command:** `["datenstrecke-server", "worker", "--pool", "highmem"]`. See [Add a pool](pools.md#add-a-pool).
- **Let the runs finish or cancel them before the update.** A run that is in the middle of a step starts that step again.

### Update an installation from a clone

Up to v0.3.0, an installation was a clone of the repository. Such an installation updates with the same two steps, in the folder of the clone. Its `.env` file and its volumes stay as they are, but `DATENSTRECKE_VERSION` no longer has an effect. Keep `DATENSTRECKE_ENCRYPTION_KEYS`, because the stored secrets can't be read without its value.

## Change the services

To change a service or to add one, write a `docker-compose.override.yml` file next to `docker-compose.yml`. Docker Compose reads both files, and an update leaves yours alone. For an example, see [Add a pool](pools.md#add-a-pool).

## Related pages

- See [Configuration](configuration.md) for every environment variable.
- See [Sign-in](sign-in.md) to connect an identity provider.
- See [Instance access](access.md) to let other people create projects.
