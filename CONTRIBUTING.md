# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `src` | The server, a [Laravel for Rust](https://github.com/laravel/rust) application. See [Server](#server) |
| `crates/engine` | The engine: compiler, check, planner, snapshot store, connections. It knows nothing of the server |
| `crates/bridge` | How the engine runs Python: processes that ask for work over a REST API on this machine. A few are kept for the next errand, and `steps/traces.py` sees to it that no step notices another |
| `crates/cli` | The command line, for projects in a folder |
| `python` | The package `datenstrecke` for Python: what steps and notebooks import, how models are trained and explained, a few database drivers, and the MCP server. It is a client of the REST API of the engine or of a server, and never opens the store itself |
| `resources/openapi.yaml` | The contract of the API. The client of the Studio is generated from it, and the tests of the server and of the MCP server hold both to it |
| `resources/js` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev). What a person fills in and sends is a [TanStack Form](https://tanstack.com/form), with the hook, the fields and the checks from `shared/form` |
| `resources/views` | The page that the Studio starts from |
| `database` | Migrations and the seeder |
| `tests/feature` | Tests of the server. `tests/e2e` and `tests/screenshots` drive the Studio in a browser |
| `Dockerfile`, `docker-compose.yml` | The deployment, from the image of a release, which `Dockerfile` builds. People download `docker-compose.yml` alone, so it holds the Caddyfile of the proxy too and needs no other file. `docker-compose.dev.yml` keeps only Postgres, Redis, MLflow and the proxy for development |
| `helm` | The Helm chart, the same deployment on Kubernetes. It needs nothing outside its folder, so a change to the proxy, the databases or the version of a third-party image goes into `docker-compose.yml` and into the chart |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |
| `examples/bikeshare` | The template that uses every feature |
| `docs` | The user documentation, built with Zensical. `docs/README.md` says how to preview it and how its screenshots are taken |

## Engine

Adding a transform type, an op, a check or a connection means adding one file to the matching folder of `crates/engine/src`, and its name to the list in the `mod.rs` of that folder. Its form in the Studio, its JSON Schema and its completion in the editor follow from its fields and their doc comments:

| To add | Folder in `crates/engine/src` | It says |
| --- | --- | --- |
| A transform type | `transforms` | Its ports, how its outputs come about, what the static check can tell, and how it reads as code (`Work`) |
| An op | `ops` | Its arguments and what it does with Polars. The same steps give its exported Python code, through the `Kit` |
| An op that is a node as well | `transforms/single.rs` | Only its name, because the op is used as it is |
| A check | `checks` | What it aggregates, and its verdict (`Rule`) |
| A connection | `connections` | Its address, its credentials, and how it reads, writes and lists. One whose driver exists only for Python is a `remote` one, with a class in `python/datenstrecke/connections` |
| A file format | `connections/formats` | How a file is read and written |
| A template | `templates` | Its files in `examples`, and the data that it starts with. Name it in the Studio's `NewProject.tsx` as well |

What concerns a fitted model is in Python, one class per file, which registers itself:

| To add | Folder in `python/datenstrecke` | Derive from |
| --- | --- | --- |
| A warning about a model | `learning/warnings` | `BaseWarning`. The Studio's title for it is in `widgets/evaluation-report/ui/Warnings.tsx` |
| The trees of another library | `learning/trees` | `BaseTreeReader` |
| A question about a version that needs the model itself | `questions` | `BaseQuestion` |

An algorithm that the form offers and that `train_auto` compares is an entry in `crates/engine/src/learning/options.json` and in the list of `python/datenstrecke/learning/algorithms.py`. A test compares the two.

What the Studio needs besides that:

- A connection type needs its name and its group in `resources/js/pages/project-settings/model/connection-types.ts`.
- An op needs an entry in the menu: its title, its group and what a new one starts with, in `resources/js/widgets/node-form/model/ops.ts`. The type of a field decides its control: the types in `ops/fields.rs` and `ops/pick.rs` tell a column from an expression, a condition or a port. A form of its own is only worth it for a builder, such as the one of `case`.
- A transform type needs its ports, its icon and its starting values: `resources/js/entities/flow/model/ports.ts`, `ui/NodeIcon.tsx` and `transformTemplate` in `model/edits.ts`.
- A function that the Studio completes and explains in expressions is an entry in `resources/js/widgets/node-form/model/functions.json`. A test of the engine runs its example and compares the result.

Then use the addition in `examples/bikeshare`, where people look up how something is written.

Results of the engine are held to files in `crates/engine/tests/golden`, which came from its predecessor in Python. A change to one of them is a change that people see in their data.

**Polars** comes from the source of Polars for Python, at the version of the package that projects install, because the engine and the exported code must give the same results. To update it, change the tag in every `Cargo.toml` that names it, and the version in `python/pyproject.toml`.

## Server

It keeps to the structure of Laravel, with a few folders of its own:

| Folder in `src` | Holds |
| --- | --- |
| `routes/api` | Addresses with the scope that each one needs, one file per subject |
| `http/handlers` | One module per resource, with Laravel's names for what can be done with it. A handler reads the input, calls one action or query, and answers |
| `http/resources` | What the API says about a thing |
| `http/middleware` | Who asks, whether they may, and the audit log |
| `actions` | Everything that writes, one file for each thing that can be done. It holds the rules, so that they also count for a job and a command, and knows nothing about HTTP |
| `queries` | Everything that reads more than one row, as methods of the models |
| `jobs`, `console` | Work for the workers, commands, and the schedule |
| `services` | Git repositories, the engine with its Python, MLflow, notebooks |
| `ai` | The assistant: its instructions and its tools |
| `access` | Scopes, roles, and what somebody holds |

- **Errors** that a person should know are a `Problem` with a stable code and a sentence. Everything else is a bug and answers 500.
- **Blocking work**, such as git or the engine, runs in `services::blocking`, so that no request waits for another.
- **A run** is a row, and so is each of its steps. A job builds one step, and `runs::advance` decides under a lock what can go next. A worker can die at any time: its job comes back after a minute.
- **The engine never starts in the process of the API** when `DATENSTRECKE_RUNTIME_URL` is set. The same program answers there, so nothing changes but where it computes.
- **Tests** check every answer against `resources/openapi.yaml` (`assert_fits`), and one test compares all routes with it.

A tool of the assistant is a file in `src/ai/tools`, which is what the model knows about it, and a function in `resources/js/widgets/assistant/model/tools.ts`, which does it in the browser. A tool of the MCP server is a function in `python/datenstrecke/mcp/tools`, listed in its `__init__.py` by what it can change.

A theme of the Studio is two hues and how strong they are, as a rule for `data-palette` in `resources/js/app/colors.css`. How light each surface is stays the same, which keeps the text readable. A font is a package of Fontsource and a rule in `fonts.css`. Both need their name in `shared/lib/appearance/store.ts` and in `pages/appearance/model/options.ts`. Write the size of a text in `rem`, so that it follows the text size, except on what is laid out in pixels, such as the canvas (`in-pixels` in `shape.css`).

## Develop

`just dev` runs Postgres, Redis, MLflow and the proxy in Docker, and everything else on your machine. A change to the Studio shows at once, and one to Rust after the build. Several checkouts can run side by side.

The commands of the application run through Cargo, such as `cargo run -- route:list` or `cargo run -- migrate`.

| Recipe | What it does |
| --- | --- |
| `just sync` | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull |
| `just upgrade` | Updates the lockfiles and installs from them |
| `just format` | Formats Rust, Python and the Studio |
| `just lint` | Lints all three without fixing anything. `just lint-rust`, `just lint-python` and `just lint-studio` do one |
| `just verify` | Everything that CI checks besides the tests: formatting, lint, types, and the Helm chart |
| `just test` | All tests but the ones in a browser. `just test-rust`, `just test-python` and `just test-studio` run one part and take arguments. The server needs a Postgres for its tests, at the address in `.env.testing`. `just test-python -m servers` tests the connections against real databases, buckets and an Iceberg catalog in Docker. Every run of the Python tests writes what it covers to `python/htmlcov/index.html`, and fails when that is less than 90 % |
| `just e2e` | Playwright against the running stack. It creates and deletes the project `e2e-studio` |
| `just gen-api-client` | Generates the typed client after `resources/openapi.yaml` changed |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It creates the projects `churn` and `playground` |
| `just down` | Stops the containers. Their volumes stay |
| `just reset` | Stops the containers and deletes their volumes, with every project in them |

An optimised build (`cargo build --release`, or the image) needs about 3 GB of memory for each job of the compiler, because Polars is compiled as a whole then. On a laptop, limit it: `cargo build --release -j 2`. Everything above builds without optimisation, which needs far less.

To try a public provider for the sign-in with `just dev`, start the stack with `PORTLESS=0`: Google takes `http://localhost:8080` for a redirect URI, but no name that ends in `.localhost`.

## Release

[release-please](https://github.com/googleapis/release-please) makes the releases from the commits on `main`:

1. Merge pull requests as usual, with **Squash and merge** and a title that is a [conventional commit](https://www.conventionalcommits.org), such as `feat(server): Log what services do`. CI checks the title.
2. `.github/workflows/release.yaml` keeps a pull request open with the title `chore(main): release X.Y.Z`. It holds the changelog and the new version in every `Cargo.toml`, both lockfiles, `python/pyproject.toml`, `docker-compose.yml` and the `Chart.yaml` of the Helm chart.
3. To run the checks on it, click **Approve workflows to run**. GitHub asks for that because a workflow opened the pull request.
4. Merge it. The workflow then tags `main` as `vX.Y.Z` and publishes the release on GitHub with its changelog.
5. It also starts `.github/workflows/images.yaml` on the new tag. That builds the image `datenstrecke` for amd64 and arm64, and pushes it to `ghcr.io/anh0ang` as `vX.Y.Z` and `latest`. Then it adds `docker-compose.yml`, which runs the image of `vX.Y.Z`, to the release for people to download. If a build fails, re-run its failed jobs soon: until then, the release has no file to download.
6. And it starts `.github/workflows/pypi.yaml` on the new tag. That builds the Python package, which holds the command line as a program, for each platform, and publishes it to [PyPI](https://pypi.org/project/datenstrecke/) as `X.Y.Z`. PyPI never takes the same version twice, so a mistake in a published package needs a new release.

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
