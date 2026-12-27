# Contributing

[Getting started](README.md#getting-started) says how to install the tools and start the stack.

## Repository

| Path | Holds |
| --- | --- |
| `datenstrecke/engine` | Compiler, check, planner, snapshot store and command line. It never imports the server |
| `datenstrecke/*` | The Django apps, after the [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide): one endpoint per operation with its own `InputSerializer`, `OutputSerializer` and `FilterSerializer` (query parameters), which are written out in full and never shared, `inline_serializer` for what is nested in them, services that write, selectors that read |
| `config` | Settings of the server |
| `frontend` | The Studio, in Feature-Sliced Design with shadcn/ui in the style of [neobrutalism.dev](https://www.neobrutalism.dev) |
| `docker`, `docker-compose.yml` | The deployment, with one folder per container in `docker`. `docker-compose.dev.yml` adds live reload |
| `examples/churn` | The golden project. Tests build it, and it is a template in the Studio |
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

A transform type also needs its ports, its icon and its starting values in the Studio: `frontend/src/entities/flow/model/ports.ts`, `ui/NodeIcon.tsx` and `transformTemplate` in `model/edits.ts`.

## Develop

| Recipe | What it does |
| --- | --- |
| `just sync` | Installs the dependencies from the lockfiles and generates the typed client. Run it after a pull |
| `just upgrade` | Updates both lockfiles and installs from them |
| `just format` | Formats both halves and sorts the imports of Python |
| `just lint` | Lints both halves without fixing anything |
| `just verify` | Everything that CI checks: formatting, lint, types and structure of both halves |
| `just test` | Engine and server tests against a throwaway Postgres, and the unit tests of the Studio. `just test-backend` and `just test-frontend` run one half and take arguments |
| `just e2e` | Playwright against the running stack. It creates and deletes the project `e2e-studio` |
| `just gen-api-client` | Regenerates the OpenAPI schema and the typed client after an endpoint changed |
| `just db-makemigrations` | Writes the migrations after a model changed. `just db-migrate` applies them in the container |
| `just manage <command>` | Runs a `manage.py` command in the container |
| `just docs` | Previews the documentation at `http://localhost:8000/datenstrecke/`. `just docs-build` builds it and finds broken links |
| `just screenshots` | Takes the screenshots of the documentation again, from the running stack. It creates the projects `churn` and `playground` |
| `just down` | Stops the stack. The volumes stay |
| `just reset` | Stops the stack and deletes its volumes, with every project in them |

## Not built yet

- Partitions and backfills
- Online serving, column lineage, search across projects, OpenLineage events, shared datasets and a Helm chart
- Changing dependencies in the Studio. Run `uv add` in a checkout and `datenstrecke push`
