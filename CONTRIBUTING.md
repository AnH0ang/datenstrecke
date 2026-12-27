# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/*` | The Django apps, after the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide). See [Django apps](#django-apps) |
| `config` | Settings of the server |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev). What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `src/shared/form` |
| `docker`, `docker-compose.yml` | The deployment, from the images of a release, with one folder per container in `docker`. `docker-compose.dev.yml` builds the images from the checkout and adds live reload. `docker-compose.e2e.yml` builds them for the [end-to-end tests](#end-to-end-tests) |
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
| `just e2e` | The [end-to-end tests](#end-to-end-tests), against a stack of their own. `just e2e-down` removes that stack |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container |
| `just manage <command>` | Runs a `manage.py` command in the container |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It creates the projects `churn` and `playground` |
| `just down` | Stops the stack. The volumes stay |
| `just reset` | Stops the stack and deletes its volumes, with every project in them |

## End-to-end tests

`just e2e` starts the production stack from images of the checkout, seeds it and runs Playwright against it. The stack has its own name, port and volumes, so it never touches the one of `just dev`. The first run on a machine needs the browser:

```bash
pnpm --dir frontend exec playwright install chromium
```

The stack stays up, so the next run starts at once. Arguments go to Playwright:

| Command | What it does |
| --- | --- |
| `just e2e runs` | Runs the tests of `runs.spec.ts` |
| `just e2e --ui` | Opens Playwright's own window, to step through a test |
| `just e2e-stack logs api` | Runs any `docker compose` command on the stack |
| `just e2e-down` | Removes the stack with everything in it. The next run seeds it again |

To look around in it, open `https://localhost:8443` and sign in with an account from `frontend/e2e/accounts.ts`. The browser warns, because Caddy signs the certificate itself. Set `E2E_PORT` to run the stacks of two worktrees side by side.

- **Sample project:** `setup.ts` creates the project `sample` from `examples/churn` and builds it once in `prod`. Tests only read it.
- **A test that writes** takes the fixture `branch`, a branch of the sample project that no other test uses. A test that changes `main` or `prod` takes `project`, a project of its own. So tests run side by side, in any order, and again on the same stack.
- **Prepare through the API, test through the Studio:** `api.ts` has helpers to commit, build and wait.
- **Find things as a person does**, by role, label or text, and wait with `expect(…)`, never for a fixed time.

CI runs the same recipe. If it fails, the artifact `e2e-report` has the report with a trace of each failed test, and the logs of the stack.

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
