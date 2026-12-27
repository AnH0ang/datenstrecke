# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/*` | The Django apps, after the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide). See [Django apps](#django-apps) |
| `config` | Settings of the server |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev). What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `src/shared/form` |
| `docker`, `docker-compose.yml` | The deployment, from the images of a release, with one folder per container in `docker`. `docker-compose.dev.yml` builds the images from the checkout and adds live reload |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |
| `examples/bikeshare` | The template that uses every feature. A test fails when a type or a field of the engine is missing in it |
| `docs` | The user documentation, built with Zensical. `docs/README.md` says how to preview it and how its screenshots are taken |

Adding a transform type, an op, a check or a connection means adding one file to the matching folder of the engine, with one class in it. The class registers itself, and its form in the Studio, its JSON Schema and its completion in the editor follow from its fields:

| To add | Folder in `datenstrecke/engine` | Derive from | The class says |
| --- | --- | --- | --- |
| A transform type | `transforms` | `BaseLazyTransform` for one that is only a plan, `BaseTrain` for one that fits a model, otherwise `BaseTransform` | Its ports, how its outputs come about, what the static check can tell, and how it reads as code |
| An op | `ops` | `BaseOp` | The arguments of the Polars method that has its name, or how it is applied and exported |
| A check | `checks` | `BaseCheck` | What it aggregates, and its verdict |
| An object store | `connections` | `BaseFileConnection` | Its address and its credentials |
| Any other connection | `connections` | `BaseConnection` | How it reads, writes and lists |

A file format is an entry in the list of `connections/formats.py`.

Then use the addition in `examples/bikeshare`, where people look up how something is written. `test_bikeshare.py` names what is missing.

A template is a class in `templates`, with its files in `examples`. Name it in `templates/__init__.py`, in `config/settings/rest.py` and in the Studio's `NewProject.tsx`.

A transform type also needs its ports, its icon and its starting values in the Studio: `frontend/src/entities/flow/model/ports.ts`, `ui/NodeIcon.tsx` and `transformTemplate` in `model/edits.ts`.

## Django apps

They follow the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide):

- **Endpoints** (`apis`) are one class per operation. Each writes its `InputSerializer`, `OutputSerializer` and `FilterSerializer` (query parameters) out in full, with `inline_serializer` for what is nested, and shares none. A serializer lists fields and computes nothing. The handler reads the input, calls one service or selector and answers.
- **Services** write. They hold every rule, so that a rule also counts for a worker and a command. Arguments are keyword-only, and the name is `<entity>_<action>`.
- **Selectors** read. What a list can be filtered by is a filter set in `filters.py`.
- **Validation:** a service calls `full_clean()` before `save()`, or `model_update` from `common/services.py`, which does both for the fields that changed. Rows that two workers can write at once go through `update_or_create`, because it locks them.
- **Errors:** services and selectors raise `ApplicationError` (400) or, through `get_object`, `NotFoundError` (404). They never raise an HTTP error, because workers call them too.
- **After the commit:** what leaves the database, such as the start of a workflow, runs in `transaction.on_commit`. If it fails, the row must say so.
- **Django admin:** what has rules or belongs in the audit log is read-only there (`BaseReadOnlyAdmin`).
- **URLs** have a name: `reverse("api:runs:run-cancel", …)`.
- **Tests** mirror the modules: `tests/services`, `tests/selectors` and `tests/apis`, plus `tests/flows` for what goes through several services. The factories of a model are in the `tests/factories.py` of its app.
- A module that covers several entities becomes a package with one module per entity, such as `runs/services`.

Where the project differs on purpose:

| The guide or its example | Here | Why |
| --- | --- | --- |
| Errors as `message` and `extra` | `drf-standardized-errors` | The typed client knows its format |
| Limit and offset | Cursor pagination | The audit log and the runs grow while somebody pages through them |
| Celery | Temporal. An activity calls one service, as a task does in the guide | Runs last for hours and wait for people |
| `ATOMIC_REQUESTS` | `@transaction.atomic` on the service | A request can wait two minutes for a worker, and would hold its database connection all the time |
| `TestCase` | pytest | Fixtures |
| `mypy` | Pyrefly | |

## Develop

| Recipe | What it does |
| --- | --- |
| `just sync` | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull |
| `just upgrade` | Updates both lockfiles and installs from them |
| `just format` | Formats both halves and sorts the imports of Python |
| `just lint` | Lints both halves without fixing anything |
| `just verify` | Everything that CI checks: formatting, lint, types and structure of both halves |
| `just test` | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments |
| `just test-benchmark` | Times the key places of the backend with pytest-benchmark. See [Benchmarks](#benchmarks) |
| `just test-codspeed` | Checks that a new benchmark also runs through CodSpeed, as in CI |
| `just e2e` | Playwright against the running stack. It creates and deletes the project `e2e-studio` |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container |
| `just manage <command>` | Runs a `manage.py` command in the container |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It creates the projects `churn` and `playground` |
| `just down` | Stops the stack. The volumes stay |
| `just reset` | Stops the stack and deletes its volumes, with every project in them |

## Benchmarks

`datenstrecke/benchmarks` times what people wait for:

| Module | Measures |
| --- | --- |
| `test_definitions.py` | Parsing the files of a project, new and from the cache, and formatting a flow |
| `test_workspace.py` | The static check, the plan and a preview |
| `test_rows.py` | Statistics and checks on 100,000 rows, and the build of a flow |
| `test_apis.py` | Whole requests against a project with 100 nodes and 20 runs |
| `test_startup.py` | The imports of the engine, which every step and every preview waits for. CodSpeed can't see them, because they run in a process of their own |

`project.py` generates that project, so that a change to `examples` never looks like a change in speed. `just test` runs every benchmark once without timing it, so that none of them breaks unnoticed.

**In CI**, `.github/workflows/benchmark.yaml` runs them through [CodSpeed](https://codspeed.io/docs) on every pull request that touches the backend. It simulates a processor instead of taking the time, so a busy runner changes nothing. CodSpeed compares the result with `main`, comments on the pull request, and shows where the time went. It counts neither the time inside Postgres nor the time spent reading and writing files.

**On your machine**, to compare a change with `main`:

1. On `main`, run `just test-benchmark --benchmark-save=main`.
2. On your branch, run `just test-benchmark --benchmark-compare --benchmark-group-by=name`. Compare the column `Min`, because other programs slow down the rest.
3. Add `-k node-list` to run only what matches. Add `--benchmark-compare-fail=min:20%` to fail when something takes 20% longer.

These are real times. They include Postgres and the disk, but on a busy machine the same code can take twice as long. Repeat a run before you believe it.

A new benchmark is a test that takes the fixture `benchmark`. Run it with `just test-codspeed` as well, because the two plugins differ in details. Read no times from its table: version 5.1 shows fast functions many times too fast. CodSpeed knows a benchmark by its file and its name, so renaming one starts its history again.

## Release

[release-please](https://github.com/googleapis/release-please) makes the releases from the commits on `main`:

1. Merge pull requests as usual, with **Squash and merge** and a title that is a [conventional commit](https://www.conventionalcommits.org), such as `feat(server): Log what services do`. CI checks the title.
2. `.github/workflows/release.yaml` keeps a pull request open with the title `chore(main): release X.Y.Z`. It holds the changelog and the new version in `pyproject.toml` and `uv.lock`.
3. To run the checks on it, click **Approve workflows to run**. GitHub asks for that because a workflow opened the pull request.
4. Merge it. The workflow then tags `main` as `vX.Y.Z` and publishes the release on GitHub with its changelog.
5. It also starts `.github/workflows/images.yaml` on the new tag. That builds the images `datenstrecke-server` and `datenstrecke-frontend` for amd64 and arm64, and pushes them to `ghcr.io/anh0ang` as `vX.Y.Z` and `latest`, which is what `docker-compose.yml` runs. If a build fails, re-run its failed jobs soon: until then, `latest` can mix two releases.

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

GitHub creates the packages of the images as private. To let everybody pull them without signing in, change the visibility of each one to public in its settings, once. A public package can't become private again.

## Not built yet

- Partitions and backfills
- Online serving, column lineage, search across projects, OpenLineage events, shared datasets and a Helm chart
- Changing dependencies in the Studio. Run `uv add` in a checkout and `datenstrecke push`
