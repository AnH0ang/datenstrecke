# datenstrecke

Build Polars pipelines and machine learning models from files, in the browser or on a laptop.

A project is a git repository of flows in YAML, Python steps and marimo notebooks. A flow is a graph of nodes that follows from references. Each result is an immutable snapshot, found by a fingerprint of everything it was made from, so a build runs only what changed and a branch shares every snapshot it did not touch.

The Studio, the command line and a text editor all work on the same files.

## Start the stack

You need Docker and [mise](https://mise.jdx.dev). mise installs the rest at the pinned versions.

```bash
just install
```

```bash
just dev
```

`just install` installs the tools and dependencies and writes `.env` with random secrets. `just dev` starts everything with live reload at `http://studio.<project>.localhost:1355` and prints the addresses. [portless](https://portless.sh) gives the stack that name, without a password or a certificate. Without it, the stack answers on plain HTTP at the port in `.env`, 8080 by default:

```bash
PORTLESS=0 just dev
```

Sign in with `DATENSTRECKE_ADMIN_EMAIL` and `DATENSTRECKE_ADMIN_PASSWORD` from `.env`, and create a project from the churn example. It comes with demo data.

| Address | What it is |
| --- | --- |
| `/` | The Studio |
| `/api/v1/schema/openapi.yaml` | The API |
| `/mlflow/` | MLflow, for people who may read a project |
| `/temporal/` | The Temporal UI, for instance administrators |
| `/admin/` | The back office of Django |

## Work on a laptop

The engine needs no server. This creates the churn example with its demo data next to the repository, and builds it:

```bash
uv run datenstrecke init ../churn --template churn
```

```bash
cd ../churn && uv run datenstrecke build
```

| Command | What it does |
| --- | --- |
| `datenstrecke init` | Creates a project |
| `datenstrecke check` | Checks files, references, expressions and derived schemas without reading data |
| `datenstrecke plan` | Says what a build would do, and why |
| `datenstrecke build` | Brings nodes up to date, here or with `--remote` on the server |
| `datenstrecke preview` | Prints the first rows of a node |
| `datenstrecke test` | Runs the flow tests against their fixtures |
| `datenstrecke push` | Commits the folder to a branch on the server |

`push` and `--remote` take `DATENSTRECKE_URL` and `DATENSTRECKE_TOKEN`. Create a token in the Studio under Account, or for CI under Settings, Members.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/*` | The Django apps: one endpoint per operation, services that write, selectors that read |
| `config` | Settings of the server |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev) |
| `docker`, `docker-compose.yml` | The deployment, from published images, with one folder per container in `docker`. `docker-compose.dev.yml` builds the images from the checkout and adds live reload |
| `docker-bake.hcl` | The images of the deployment and their names. CI and `just images` build what it lists |
| `.github` | The workflows: Check for every pull request and main, Images to build and publish, Release for a version tag |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |

Adding a node type, an op, a check or a connection means adding one file in the matching folder of the engine. Its form in the Studio, its JSON Schema and its completion in the editor follow from the class.

## Develop

| Recipe | What it does |
| --- | --- |
| `just sync` | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull |
| `just upgrade` | Updates both lockfiles and installs from them |
| `just format` | Formats both halves and sorts the imports of Python |
| `just lint` | Lints both halves without fixing anything |
| `just verify` | Everything that CI checks: formatting, lint, types and structure of both halves, and the workflows |
| `just test` | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments |
| `just e2e` | Playwright against the running stack. It creates and deletes the project `e2e-studio` |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container |
| `just manage <command>` | Runs a `manage.py` command in the container |
| `just down` | Stops the stack. The volumes stay |
| `just reset` | Stops the stack and deletes its volumes, with every project in them |
| `just images` | Builds the production images from the checkout, tagged `local` |
| `just release` | Tags main with its version and pushes the tag, which starts a release |

## Deploy

Copy `.env.example` to `.env` on the server, fill it in, and start the production stack. It runs the images that CI publishes to `ghcr.io`, for `linux/amd64` and `linux/arm64`, so the server builds nothing:

```bash
docker compose up -d
```

- `DATENSTRECKE_VERSION` is the release to run, such as `v0.2.0`. Without it the stack runs `latest`. To update, change it, then run `docker compose pull` and `docker compose up -d`.
- The images are private as long as the repository is. Sign in once with `docker login ghcr.io` and a token that may read packages.
- `DATENSTRECKE_HOST` is the public name. Caddy gets a certificate for it.
- `OIDC_SERVER_URL`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` connect an identity provider. Then set `DATENSTRECKE_PASSWORD_SIGN_IN=false`.
- `DATENSTRECKE_STORE` moves the snapshots to a bucket, such as `s3://bucket/prefix`.
- `DATENSTRECKE_ENCRYPTION_KEYS` encrypts connection secrets. Without it they cannot be read, so back it up apart from the database.
- Back up the volumes `pgdata`, `repos`, `store`, `data` and `mlartifacts`.
- The API and the workers log one JSON object per line. With `DJANGO_DEBUG=true` they log text instead.

A worker runs the Python code of projects. Whoever may write code in a project can do what its worker can do, so give projects that must not trust each other their own pools on their own machines.

To run the production stack from a checkout instead, build the images and name their tag:

```bash
just images
```

```bash
DATENSTRECKE_VERSION=local docker compose up -d
```

## Release

The version is the one in `pyproject.toml`. To release, change it in a pull request, merge it, and tag main:

```bash
uv version --bump minor
```

```bash
just release
```

`just release` pushes the tag `v<version>`. The Release workflow then builds the images for both platforms, starts the production stack from them, moves `latest`, and last publishes the release on GitHub with notes from the merged pull requests. If a step fails, nothing that people pull has changed, and the workflow can run again.

| Tag of an image | Is |
| --- | --- |
| `v0.2.0` | That release |
| `latest` | The newest release |
| `edge` | The newest build of main that started |
| `sha-<commit>` | The build of one commit of main |

Only plain versions are released, not ones with a suffix such as `0.3.0rc1`. Every image carries a signed record of how it was built and a list of what it contains.

## Not built yet

- Partitions and backfills
- Online serving, column lineage, search across projects, OpenLineage events, shared datasets and a Helm chart
- Changing dependencies in the Studio. Run `uv add` in a checkout and `datenstrecke push`
