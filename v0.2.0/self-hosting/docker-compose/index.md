datenstrecke runs as a set of containers on one host. One Compose file starts the Studio, the API, two workers, PostgreSQL, Temporal, MLflow, and a proxy that gets a TLS certificate for your hostname.

> [!WARNING]
>
> A worker runs the Python code of projects. Whoever can write code in a project can do what its worker can do. Give projects that must not trust each other their own [pools](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/pools/index.md>) on their own machines.

## Before you begin

Make sure that you have the following:

- A server with [Docker](<https://docs.docker.com/engine/install/>) and Docker Compose 5.3 or newer, which `docker compose version` shows
- A hostname that points to the server, such as `datenstrecke.example.com`
- Ports 80 and 443 of the server reachable from the internet, so that the proxy can get a certificate
- Optional: An identity provider that speaks OpenID Connect

## Configure the installation

1. On the server, clone the repository and go to its folder:

   ```bash
   git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
   ```
2. Write a `.env` file with random secrets:

   ```bash
   sh docker/env.sh
   ```

   The script copies `.env.example` and replaces every `change-me` value with a random one.
3. Open `.env` in an editor and set the hostname:

   .env

   ```bash
   DATENSTRECKE_HOST=datenstrecke.example.com
   ```
4. Set the email address of the first administrator:

   .env

   ```bash
   DATENSTRECKE_ADMIN_EMAIL=you@example.com
   ```
5. Choose how people sign in. For an identity provider, set the `OIDC_` variables and turn password sign-in off. See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/sign-in/index.md>).

For every variable, see [Configuration](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/configuration/index.md>).

> [!WARNING]
>
> `DATENSTRECKE_ENCRYPTION_KEYS` and `DJANGO_SECRET_KEY` together encrypt the secrets of connections and channels. Without both values, the secrets can't be read. Back the `.env` file up apart from the database.

## Start the stack

1. Sign in to the GitHub container registry, with your GitHub username and a [personal access token (classic)](<https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-with-a-personal-access-token-classic>) that has the `read:packages` scope as the password:

   ```bash
   docker login ghcr.io
   ```
2. Pull the images of the newest release and start the containers:

   ```bash
   docker compose up -d
   ```
3. Wait until the API is healthy:

   ```bash
   docker compose ps
   ```
4. Open `https://datenstrecke.example.com` in a browser and sign in.

The images are built for `linux/amd64` and `linux/arm64`. To stay on one release, set `DATENSTRECKE_VERSION` in `.env`. See [Configuration](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/configuration/index.md#version>).

The first start creates the databases, runs the migrations, writes the preset roles and pools, and gives the first administrator the `instance-admin` role.

## What runs

| Service | Role |
| --- | --- |
| `proxy` | Caddy. It ends TLS and routes requests. It's the only service that publishes ports. |
| `frontend` | The Studio. It serves the files of the web app to the proxy. |
| `api` | The API server. |
| `worker` | A worker of the `default` pool. It runs the steps of builds. |
| `worker-interactive` | A worker of the `interactive` pool. It runs previews, checks, and notebook sessions. |
| `postgres` | PostgreSQL. It holds the state of datenstrecke, Temporal, and MLflow in separate databases. |
| `temporal`, `temporal-ui` | Temporal, which orchestrates runs and schedules, and its web interface. |
| `mlflow` | MLflow, which tracks models and their versions. |
| `migrate` | A one-off job at each start. It creates the namespace of Temporal, applies the database migrations, and writes the preset roles and pools. |

The API and the workers log one JSON object per line. To follow them, run `docker compose logs -f api worker worker-interactive`.

For how the services work together, see [Architecture](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/architecture/index.md>).

## Addresses

The proxy serves everything under one hostname:

| Address | What it is | Who can open it |
| --- | --- | --- |
| `/` | The Studio | Everybody who can sign in |
| `/api/v1/schema/openapi.yaml` | The schema of the API | Everybody who can sign in |
| `/mlflow/` | MLflow | People who can read a project |
| `/temporal/` | The Temporal web interface | Instance administrators |
| `/admin/` | The Django admin | Django superusers. See [Instance access](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/access/index.md#the-django-admin>) |

The proxy asks the API before each request to MLflow, Temporal, and notebook sessions, so these services aren't reachable without a session.

## Keep the snapshots in a bucket

By default, snapshots are files in a Docker volume. To keep them in object storage instead, set `DATENSTRECKE_STORE` to an fsspec URL before the first build:

.env

```bash
DATENSTRECKE_STORE=s3://acme-datenstrecke/store
```

The API and the workers read and write the store with the credentials that their containers find, such as the role of the machine that they run on.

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

1. If `.env` sets `DATENSTRECKE_VERSION`, change it to the new release.
2. Get the new Compose file:

   ```bash
   git pull
   ```
3. Pull the new images:

   ```bash
   docker compose pull
   ```
4. Restart the containers, and remove those that the new Compose file no longer has:

   ```bash
   docker compose up -d --remove-orphans
   ```
5. Restart the proxy, because it reads its configuration from the repository only when it starts:

   ```bash
   docker compose restart proxy
   ```

Before a new version of Temporal starts, a step of the `temporal` service updates its tables. The `migrate` job applies database migrations before the API and the workers start. Workers get 40 seconds to hand over what they're doing before they stop, and a run goes on after its worker restarts.

## Related pages

- See [Configuration](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/configuration/index.md>) for every environment variable.
- See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/sign-in/index.md>) to connect an identity provider.
- See [Instance access](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/access/index.md>) to let other people create projects.
