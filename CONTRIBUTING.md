# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/mcp` | The MCP server for AI agents, a client of the HTTP API. A tool is a function in `tools`, listed in `tools/__init__.py` by what it can change |
| `datenstrecke/server` | The API server, the Temporal workers and their commands, with [Litestar](https://litestar.dev), in the structure of [litestar-fullstack](https://github.com/litestar-org/litestar-fullstack). See [Server](#server) |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev). What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `src/shared/form`. Litestar serves it: the built files in a release, and in development the ones of the Vite server, which the proxy puts at `/static/studio/` |
| `Dockerfile`, `docker-compose.yml` | The deployment, from the image of a release, which `Dockerfile` builds. People download `docker-compose.yml` alone, so it holds the Caddyfile of the proxy too and needs no other file. `docker-compose.dev.yml` builds the image from the checkout, runs the Vite server next to it, adds live reload, and keeps the dependencies in volumes, where each container installs what is missing when it starts |
| `helm` | The Helm chart, the same deployment on Kubernetes. It needs nothing outside its folder, so a change to the proxy, the databases or the version of a third-party image goes into `docker-compose.yml` and into the chart |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |
| `examples/bikeshare` | The template that uses every feature. A test fails when a type or a field of the engine is missing in it |
| `docs` | The user documentation, built with Zensical. `docs/README.md` says how to preview it and how its screenshots are taken |

Adding a transform type, an op, a check or a connection means adding one file to the matching folder of the engine, with one class in it. The class registers itself, and its form in the Studio, its JSON Schema and its completion in the editor follow from its fields:

| To add | Folder in `datenstrecke/engine` | Derive from | The class says |
| --- | --- | --- | --- |
| A transform type | `transforms` | `BaseLazyTransform` for one that is only a plan, `BaseSingleTransform` for an op that is a node as well, `BaseTrain` for one that fits a model, otherwise `BaseTransform` | Its ports, how its outputs come about, what the static check can tell, and how it reads as code |
| An op | `ops` | `BaseOp` for one Polars method that has its name, `BaseColumnsOp` for one that changes several columns alike, `BaseComputedOp` for one that adds columns by SQL, otherwise `BaseBuiltOp` | The arguments, the change, the SQL, or the Polars calls. Its exported code follows from them |
| A check | `checks` | `BaseCheck` | What it aggregates, and its verdict |
| A warning about a model | `learning/warnings` | `BaseWarning` | When it warns, and what to do about it. The Studio's title for it is in `widgets/evaluation-report/ui/Warnings.tsx` |
| The trees of another library | `learning/trees` | `BaseTreeReader` | Which estimators it reads, and their nodes |
| A question about a version that needs the model itself | `questions` | `BaseQuestion` | Its answer. An endpoint in `server/domain/registry` asks it on the interactive pool |
| An object store | `connections` | `BaseFileConnection` | Its address and its credentials |
| A database with a driver of its own | `connections` | `BaseRowsConnection` when SQLAlchemy speaks its SQL, otherwise `BaseDriverConnection` | How to connect, and the query that lists its tables. Its driver is an extra in `pyproject.toml` |
| Any other connection | `connections` | `BaseConnection` | How it reads, writes and lists |

A connection type also needs its name and its group in the Studio: `frontend/src/pages/project-settings/model/connection-types.ts`.

A file format is an entry in the list of `connections/formats.py`. An algorithm that the form offers and that `train_auto` compares is an entry in the list of `learning/algorithms.py`.

A kind of language model for the assistant is a class in `server/domain/assistant/providers` that derives from `BaseProvider`. Name it in `ProviderType` of `server/domain/assistant/schemas.py` and in the Studio's `LanguageModelForm.tsx`. A tool of the assistant is a class in `server/domain/assistant/tools`, which is what the model knows about it, and a function in `frontend/src/widgets/assistant/model/tools.ts`, which does it in the browser. A test compares the two.

A public provider for the sign-in, such as Google, is a class in `server/domain/accounts/providers.py`, a group of keys in `server/settings.py` and `docker-compose.yml`, and its logo in the Studio's `ProviderIcon.tsx`. It must say whether an address is verified, because members are added by their address. To try one with `just dev`, start the stack with `PORTLESS=0`: Google takes `http://localhost:8080` for a redirect URI, but no name that ends in `.localhost`.

What the Studio asks about rows outside of a flow, such as a chart or a correlation, is a class in `explorations` that derives from `BaseExploration`. It also needs an endpoint in `server/domain/explorations`.

The type of a field of an op decides its control in the Studio. The types in `ops/fields.py` and `ops/pick.py` tell a column from an expression, a condition or a port. An op also needs an entry in the menu: its title, its group and what a new one starts with, in `frontend/src/widgets/node-form/model/ops.ts`. A form of its own is only worth it for a builder, such as the one of `case`.

What Polars lacks is a function in `functions`. Ops use it, the exported code calls it, and steps can import it from `datenstrecke`. It may not need a new library, because the engine runs with the lockfile of each project.

A function that the Studio completes and explains in expressions is an entry in `frontend/src/widgets/node-form/model/functions.json`. A test of the engine runs its example and compares the result.

Then use the addition in `examples/bikeshare`, where people look up how something is written. `test_bikeshare.py` names what is missing.

A theme of the Studio is two hues and how strong they are, as a rule for `data-palette` in `frontend/src/app/colors.css`. How light each surface is stays the same, which keeps the text readable. A font is a package of Fontsource and a rule in `fonts.css`. Both need their name in `shared/lib/appearance/store.ts` and in `pages/appearance/model/options.ts`. Write the size of a text in `rem`, so that it follows the text size, except on what is laid out in pixels, such as the canvas (`in-pixels` in `shape.css`).

A template is a class in `templates`, with its files in `examples`. Name it in `templates/__init__.py`, in `server/domain/projects/schemas.py` and in the Studio's `NewProject.tsx`.

An op that is a node as well has its settings in a class of their own, without the ones that name ports. The op and the transform both derive from it, so they can't drift apart, and the Studio shows the form of the op for both.

A transform type also needs its ports, its icon and its starting values in the Studio: `frontend/src/entities/flow/model/ports.ts`, `ui/NodeIcon.tsx` and `transformTemplate` in `model/edits.ts`.

## Server

Everything in `datenstrecke/server` is asynchronous, from the request to the database:

| Folder | Holds |
| --- | --- |
| `core.py`, `settings.py`, `config.py` | How the application is put together, the environment variables, and the database |
| `db` | The models (SQLAlchemy), the migrations (Alembic), and the sessions |
| `domain/<area>` | One area each, such as `runs`: `controllers`, `services`, `queries`, `schemas.py`, and for what Temporal runs `workflows.py` and `activities.py` |
| `integrations` | Git, the engine's process, Temporal, MLflow and the snapshot store. Nothing else talks to them |
| `lib` | What every area uses: errors, pages, encryption, the OpenAPI document |

- **Controllers** have one handler per operation. It names its scopes as a guard (`Requires(Scope.FLOW_RUN)`), calls a service or a query, commits, and answers with a class of `schemas.py`. An address without a guard is still only for people who are signed in, unless it says `public=True`.
- **Services** write. They derive from `BaseService` and hold every rule, so that a rule also counts for a worker and a command. They flush and leave the commit to the caller, who knows what belongs together. Only a service that then waits for something else, such as Temporal or the engine, commits first.
- **Queries** are functions that read. One question to the database is one statement: load relations in it, or join them. A test with `queries_counted` keeps a list from asking once per row.
- **Schemas** are [msgspec](https://jcristharif.com/msgspec/) classes that derive from `Input` or `Output`. A type and its `Meta` are the validation.
- **Errors:** services and queries raise `ApplicationError` (400) or `NotFoundError` (404). They never raise an HTTP error, because workers call them too.
- **After the commit:** what leaves the database, such as the start of a workflow, goes through `session.after_commit`. If it fails, the row must say so.
- **The event loop** must never wait for a disk, git or the engine. Such work runs in a thread with `sync_to_thread`, or in the process of the engine. Give the database connection back with a commit before you wait for another service.
- **The engine** runs each task in a process of its own. A worker of the `interactive` pool starts some before they are needed (`integrations/engines.py`), because loading their libraries takes longer than most checks.
- **A GET** reads without a transaction. One that has to write says `writes=True`.
- **Migrations** are made with `just db-makemigrations "what changes"`, and a test fails when one is missing. The first one also takes over a database of version 0.3, which Django had made.
- **Tests** are in the `tests` folder of each area. They run against a real Postgres, with rows from `server/tests/factories.py`. The fixture `inline` replaces Temporal and runs the engine in the process of the test. Only `runs/tests/test_process.py` starts the engine as a worker does.

## Develop

| Recipe | What it does |
| --- | --- |
| `just sync` | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull |
| `just upgrade` | Updates both lockfiles and installs from them |
| `just format` | Formats both halves and sorts the imports of Python |
| `just lint` | Lints both halves without fixing anything |
| `just verify` | Everything that CI checks: formatting, lint, types and structure of both halves, and the Helm chart. `just verify-chart` checks only the chart |
| `just test` | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments. `just test-backend -m servers` tests the connections against MySQL, SQL Server, Oracle and an Iceberg catalog in Docker, whose images take about 11 GB. Every run of pytest writes what it covers to `htmlcov/index.html`. `just test` also fails when all backend tests together cover less than 90 % |
| `just e2e` | Playwright against the running stack. It creates and deletes the project `e2e-studio` |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations <message>` | Writes a migration after a model changed, by comparing the models with the database of the running stack. `just db-migrate` applies it |
| `just server <command>` | Runs a command of `datenstrecke-server` in the container, such as `users create-admin`. `just server --help` lists them |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It creates the projects `churn` and `playground` |
| `just down` | Stops the stack. The volumes stay |
| `just reset` | Stops the stack and deletes its volumes, with every project in them. The next start downloads the dependencies again |

## Release

[release-please](https://github.com/googleapis/release-please) makes the releases from the commits on `main`:

1. Merge pull requests as usual, with **Squash and merge** and a title that is a [conventional commit](https://www.conventionalcommits.org), such as `feat(server): Log what services do`. CI checks the title.
2. `.github/workflows/release.yaml` keeps a pull request open with the title `chore(main): release X.Y.Z`. It holds the changelog and the new version in `pyproject.toml`, `uv.lock`, `docker-compose.yml` and the `Chart.yaml` of the Helm chart.
3. To run the checks on it, click **Approve workflows to run**. GitHub asks for that because a workflow opened the pull request.
4. Merge it. The workflow then tags `main` as `vX.Y.Z` and publishes the release on GitHub with its changelog.
5. It also starts `.github/workflows/images.yaml` on the new tag. That builds the image `datenstrecke` for amd64 and arm64, and pushes it to `ghcr.io/anh0ang` as `vX.Y.Z` and `latest`. Then it adds `docker-compose.yml`, which runs the image of `vX.Y.Z`, to the release for people to download. If a build fails, re-run its failed jobs soon: until then, the release has no file to download.
6. And it starts `.github/workflows/pypi.yaml` on the new tag. That builds the Python package and publishes it to [PyPI](https://pypi.org/project/datenstrecke/) as `X.Y.Z`. PyPI never takes the same version twice, so a mistake in a published package needs a new release.

| Title | Version before 1.0 | Version from 1.0 on |
| --- | --- | --- |
| `fix: …`, `perf: …` | 0.1.0 → 0.1.1 | 1.1.0 → 1.1.1 |
| `feat: …` | 0.1.0 → 0.2.0 | 1.1.0 → 1.2.0 |
| `feat!: …`, or any other type with `!` | 0.1.0 → 0.2.0 | 1.1.0 → 2.0.0 |
| `docs`, `refactor`, `build`, `chore`, `ci`, `style`, `test` | No release of their own, and not in the changelog | The same |

- **To choose the version**, such as 1.0.0, merge a commit with the line `Release-As: 1.0.0` at the end of its message.
- **To correct an entry of the changelog** before its release, edit the description of its merged pull request, and write the right message between the lines `BEGIN_COMMIT_OVERRIDE` and `END_COMMIT_OVERRIDE`. The next run takes it from there.
- Never change the version by hand. `.release-please-manifest.json` holds the last one, and `release-please-config.json` the rules.

The workflow needs two settings of the repository. Under **Settings** > **Actions** > **General**, turn on **Allow GitHub Actions to create and approve pull requests**. Under **Settings** > **General** > **Pull Requests**, set the default message for squash merging to **Pull request title and commit details**. Otherwise GitHub takes the message of the commit when there is only one, and nothing checks that.

GitHub creates the package of the image as private. To let everybody pull it without signing in, change its visibility to public in its settings, once. A public package can't become private again.

PyPI needs no token. It trusts the workflow, once the owner of the project on PyPI has added it as a [trusted publisher](https://docs.pypi.org/trusted-publishers/) with the owner `AnH0ang`, the repository `datenstrecke`, the workflow `pypi.yaml` and the environment `pypi`. Before the first release there is no project yet, so add it as a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for the name `datenstrecke`. If a release came first, add the publisher and re-run the failed job.

## Not built yet

- Partitions and backfills
- Online serving, column lineage, search across projects, OpenLineage events and shared datasets
- Changing dependencies in the Studio. Run `uv add` in a checkout and `datenstrecke push`
