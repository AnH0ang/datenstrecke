# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/mcp` | The MCP server for AI agents, a client of the HTTP API. A tool is a function in `tools`, listed in `tools/__init__.py` by what it can change |
| `datenstrecke/*` | The Django apps, after the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide). See [Django apps](#django-apps) |
| `datenstrecke/frontend` | The Django app that serves the Studio: its page, and where the page finds the files that Vite serves or has built |
| `config` | Settings of the server |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev). What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `src/shared/form`. Django serves it through [django-vite](https://github.com/MrBin99/django-vite): the built files in a release, and in development the ones of the Vite server, which the proxy puts at `/static/studio/` |
| `Dockerfile`, `docker-compose.yml` | The deployment, from the image of a release, which `Dockerfile` builds. People download `docker-compose.yml` alone, so it holds the Caddyfile of the proxy too and needs no other file. `docker-compose.dev.yml` builds the image from the checkout, runs the Vite server next to it, adds live reload, and keeps the dependencies in volumes, where each container installs what is missing when it starts |
| `helm` | The Helm chart, the same deployment on Kubernetes. It needs nothing outside its folder, so a change to the proxy, the databases or the version of a third-party image goes into `docker-compose.yml` and into the chart |
| `e2e` | The end-to-end tests of the Studio, in `studio`, and the scripts that take the screenshots of the documentation, in `screenshots`. Both are Python, with Playwright and pytest, and show the sample projects that `seed.py` creates through the API |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |
| `examples/bikeshare` | The template that uses every feature. A test fails when a type or a field of the engine is missing in it |
| `docs` | The user documentation, built with Zensical. `docs/README.md` says how to preview it and how its screenshots are taken |

Adding a transform type, an op, a check or a connection means adding one file to the matching folder of the engine, with one class in it. The class registers itself, and its form in the Studio, its JSON Schema and its completion in the editor follow from its fields:

| To add | Folder in `datenstrecke/engine` | Derive from | The class says |
| --- | --- | --- | --- |
| A transform type | `transforms` | `BaseLazyTransform` for one that is only a plan, `BaseSingleTransform` for an op that is a node as well, `BaseTrain` for one that fits a model, `BaseTrainUnlabeled` for one that does so without a target, otherwise `BaseTransform` | Its ports, how its outputs come about, what the static check can tell, and how it reads as code |
| An op | `ops` | `BaseOp` for one Polars method that has its name, `BaseColumnsOp` for one that changes several columns alike, `BaseComputedOp` for one that adds columns by SQL, otherwise `BaseBuiltOp` | The arguments, the change, the SQL, or the Polars calls. Its exported code follows from them |
| A check | `checks` | `BaseRowCheck` for a rule about every row, which gets a tolerance, otherwise `BaseCheck` | What it aggregates, its bounds, and its verdict |
| A warning about a model | `learning/warnings` | `BaseWarning` | When it warns, and what to do about it. The Studio's title for it is in `widgets/evaluation-report/ui/Warnings.tsx` |
| The trees of another library | `learning/trees` | `BaseTreeReader` | Which estimators it reads, and their nodes |
| A question about a version that needs the model itself | `questions` | `BaseQuestion` | Its answer. An endpoint in `datenstrecke/registry` asks it on the interactive pool |
| An object store | `connections` | `BaseFileConnection` | Its address and its credentials |
| A database with a driver of its own | `connections` | `BaseRowsConnection` when SQLAlchemy speaks its SQL, otherwise `BaseDriverConnection` | How to connect, and the query that lists its tables. Its driver is an extra in `pyproject.toml` |
| Any other connection | `connections` | `BaseConnection` | How it reads, writes and lists |
| A way to the next page of a web service | `connections/pages` | `BasePages` | The parameters or the address of the next page. Its name in the Studio is in `widgets/node-form/ui/RequestField.tsx` |

A Python package can add the same four families from outside, through entry points. `docs/build/plugins.md` says how, and a test runs its example. The base classes are what plugins derive from, so a change to one of them can break a plugin.

A check also needs its title and its starting values in the Studio, in `frontend/src/widgets/node-form/model/checks.ts`, and its fields in `ui/CheckForm.tsx` beside it. Without them, it can only be edited as YAML.

A connection type also needs its name and its group in the Studio: `frontend/src/pages/project-settings/model/connection-types.ts`.

A file format is an entry in the list of `connections/formats.py`. An algorithm that the form offers and that `train_auto` compares is an entry in the list of `learning/algorithms.py`, one for clusters in `learning/unlabeled/clusterers.py`, and one for forecasts in `learning/forecasting/forecasters.py`.

A kind of language model for the assistant is a class in `datenstrecke/assistant/providers` that derives from `BaseProvider`. Name it in `TYPES` of `assistant/apis/language_models.py` and in the Studio's `LanguageModelForm.tsx`. A tool of the assistant is a class in `datenstrecke/assistant/tools`, which is what the model knows about it, and a function in `frontend/src/widgets/assistant/model/tools.ts`, which does it in the browser. A test compares the two. What can quote a value of a row, such as an error or a log, goes through `model/masking.ts` when the model may not see rows.

A kind of channel for notifications is a class in `datenstrecke/connections/channels` that derives from `BaseWebhookKind`, or from `BaseChannelKind` when it takes no JSON. Name it in `Channel.Kind`, in `config/settings/rest.py` and in the Studio's `channel-kinds.ts`. An event that a rule can name is in `engine/notify.py`, with its title in `runs/services/notifications.py` and in the Studio's `rules.ts`.

A public provider for the sign-in, such as Google, is an app in `config/settings/oidc.py`, its keys in `docker-compose.yml` and its logo in the Studio's `ProviderIcon.tsx`. It must say whether an address is verified, because members are added by their address. To try one with `just dev`, start the stack with `PORTLESS=0`: Google takes `http://localhost:8080` for a redirect URI, but no name that ends in `.localhost`.

What the Studio asks about rows outside of a flow, such as a chart or a correlation, is a class in `explorations` that derives from `BaseExploration`. It also needs an endpoint in the Django app `datenstrecke/explorations`.

The lineage of a column is worked out in the browser, by `frontend/src/entities/flow/model/follow.ts`. It knows an op that names its new columns in `into`, or that the check of the flow knows the columns of. An op that makes columns in another way needs a case in `opFollow`.

An item of a report is a class in `reports/items`, which derives from `BaseDataItem` when it shows data. The Studio draws it in `pages/reports/report-detail/ui/ReportItemCard.tsx`. A kind of chart is a case of `Drawing` in `explorations/drawing.py`, which charts and reports share, and is drawn by `ChartPlot.tsx` in `widgets/chart-builder`. Which settings go together stands in both, in `problems` and in `allows` of `model/spec.ts`.

The type of a field of an op decides its control in the Studio. The types in `ops/fields.py` and `ops/pick.py` tell a column from an expression, a condition or a port. An op also needs an entry in the menu: its title, its group and what a new one starts with, in `frontend/src/widgets/node-form/model/ops.ts`. A form of its own is only worth it for a builder, such as the one of `case`.

What Polars lacks is a function in `functions`. Ops use it, the exported code calls it, and steps can import it from `datenstrecke`. It may not need a new library, because the engine runs with the lockfile of each project.

A function that the Studio completes and explains in expressions is an entry in `frontend/src/widgets/node-form/model/functions.json`. A test of the engine runs its example and compares the result.

Then use the addition in `examples/bikeshare`, where people look up how something is written. `test_bikeshare.py` names what is missing.

A theme of the Studio is two hues and how strong they are, as a rule for `data-palette` in `frontend/src/app/colors.css`. How light each surface is stays the same, which keeps the text readable. A font is a package of Fontsource and a rule in `fonts.css`. Both need their name in `shared/lib/appearance/store.ts` and in `pages/appearance/model/options.ts`. Write the size of a text in `rem`, so that it follows the text size, except on what is laid out in pixels, such as the canvas (`in-pixels` in `shape.css`).

A template is a class in `templates`, with its files in `examples`. Name it in `templates/__init__.py`, in `config/settings/rest.py` and in the Studio's `NewProject.tsx`.

An op that is a node as well has its settings in a class of their own, without the ones that name ports. The op and the transform both derive from it, so they can't drift apart, and the Studio shows the form of the op for both.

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
- **Tests** mirror the modules: `tests/services`, `tests/selectors` and `tests/apis`, plus `tests/flows` for what goes through several services. The factories of a model are in the `tests/factories.py` of its app. The fixture `inline` replaces Temporal and runs the engine in the process of the test. Only `runs/tests/flows/test_process.py` starts the engine as a worker does.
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
| `just verify` | Everything that CI checks: formatting, lint, types and structure of both halves, and the Helm chart. `just verify-chart` checks only the chart |
| `just test` | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments. `just test-backend -m servers` tests the connections against MySQL, SQL Server, Oracle and an Iceberg catalog in Docker, whose images take about 11 GB. Every run of pytest writes what it covers to `htmlcov/index.html`. `just test` also fails when all backend tests together cover less than 90 % |
| `just seed` | Creates the sample projects `churn`, `bikeshare` and `playground` in the running stack, which takes a few minutes. One that exists stays as it is. Name a project to get only that one. `--fresh` deletes them first, with everything in them, for example after a change to an example |
| `just e2e` | Playwright against the running stack. It seeds `churn` first. Each test works on a branch of its own, `e2e-…`, and deletes it afterwards. Arguments go to pytest, such as `-k editor`, or `--headed -n 0` to watch the browser. `uv run playwright install chromium` downloads that browser once, and again after an upgrade of Playwright. For another stack, set `DATENSTRECKE_URL` |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container |
| `just manage <command>` | Runs a `manage.py` command in the container |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It seeds all sample projects first |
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
- Online serving, lineage across projects, OpenLineage events and shared datasets
