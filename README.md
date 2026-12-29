<div align="center">
  <img src="docs/assets/logo.svg" alt="" width="72">
  <h1>datenstrecke</h1>
  <p>Build Polars pipelines and machine learning models from files, in the browser or on a laptop.</p>
  <p>
    <a href="https://anh0ang.github.io/datenstrecke/">Documentation</a> ·
    <a href="https://anh0ang.github.io/datenstrecke/quickstart/">Quickstart</a> ·
    <a href="https://anh0ang.github.io/datenstrecke/self-hosting/docker-compose/">Self-hosting</a>
  </p>
</div>

![The Studio with the flow of the churn example: datasets and transforms on the canvas, and the inspector of the selected node](docs/images/flow-canvas.png)

## Highlights

- **Files in git**: a project is a repository of YAML flows, Python steps and [marimo](https://marimo.io) notebooks. The Studio, the command line and your editor all work on the same files.
- **Low code, or code**: transform data in a query builder that shows the rows after each step, in SQL, or with a plain Python function.
- **Look at the data**: column profiles, filters, charts and correlations for every dataset, and SQL over all of them.
- **Builds only what changed**: each result is an immutable snapshot, found by a fingerprint of everything it was made from. Branches share the snapshots they did not touch.
- **Models included**: let several algorithms compete or train any estimator with the scikit-learn interface, see what a model depends on and where it fails, compare its versions and promote one. [MLflow](https://mlflow.org) keeps track.
- **Safe to publish**: checks stop bad data, approvals wait for a person, and a branch shows its diff and the plan for production before it is merged.
- **Fast**: the engine is written in Rust. A check or a plan of a project takes a few hundredths of a second.
- **Runs that last**: schedules, retries and runs that survive a restart.
- **Made for teams**: roles per environment, service accounts and an audit log.
- **An assistant with your own model**: describe a change, and it appears on the canvas, unsaved. Connect OpenAI, Anthropic, or a server of your own.
- **Ready for AI agents**: an [MCP server](https://anh0ang.github.io/datenstrecke/reference/mcp/) lets an agent work on a branch, with only the scopes that you give it.
- **No server needed**: the engine builds the same project on a laptop, from the command line.

## Getting started

You need [Docker](https://docs.docker.com/get-docker/) and [mise](https://mise.jdx.dev), activated in your shell.

```bash
git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
mise install   # the tools, at the pinned versions
just install   # the dependencies, and .env with random secrets
just dev       # the whole stack, with live reload
```

The first start compiles the engine with [Polars](https://pola.rs), which takes some minutes. `just dev` prints the address of the Studio. Sign in with `DATENSTRECKE_ADMIN_EMAIL` and `DATENSTRECKE_ADMIN_PASSWORD` from `.env`, create a project from the churn example, and click **Build**. The [quickstart](https://anh0ang.github.io/datenstrecke/quickstart/) goes on from there.

To try the engine without a server, you only need [uv](https://docs.astral.sh/uv/):

```bash
uvx datenstrecke init churn --template churn
cd churn && uv run datenstrecke build
```

To run datenstrecke on a server of your own, see [Deploy with Docker Compose](https://anh0ang.github.io/datenstrecke/self-hosting/docker-compose/).

## How it is built

The server is a [Laravel for Rust](https://github.com/laravel/rust) application, and the engine is a Rust library inside of it, on Polars. The Python code of a project, such as a step, a notebook or the training of a model, runs in processes of its own and talks to the engine over a REST API. The Studio is a React application.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) describes the repository, the recipes for development and what is not built yet.

## License

Copyright 2026 An Hoang. Licensed under the [Apache License 2.0](LICENSE).
