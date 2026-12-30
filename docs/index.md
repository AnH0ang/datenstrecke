---
title: "Welcome to datenstrecke"
description: "The low-code studio for Polars pipelines and machine learning, with every step in git."
---

datenstrecke builds data pipelines and machine learning models from files that you keep in git.
You describe a pipeline as a flow of datasets and transforms in YAML, add Python where YAML isn't enough, and let the engine work out what to run.

![The Studio with the flow of the churn example: datasets and transforms on the canvas, and the inspector of the selected node](images/flow-canvas.png)

Three ideas carry the rest of this documentation:

- **A project is a git repository.** It holds flows in YAML, Python functions, and marimo notebooks. The Studio, the command line, and a text editor all work on the same files.
- **A flow is a graph of datasets and transforms.** A dataset holds a result: a table, a model, or an evaluation. A transform reads datasets and writes datasets. The graph follows from the inputs and outputs that each transform names.
- **Every result is a snapshot.** The engine identifies a snapshot by a fingerprint of everything it was made from. A build runs only what changed, and a branch shares every snapshot that it didn't touch.

## Get started

A demo of the Studio runs at [demo.datenstrecke.com](https://demo.datenstrecke.com). Anybody can sign up there, and a new account sees a project once somebody gives it a role in it.
To try everything right away, start with a quickstart:

<div class="grid cards" markdown>

-   :lucide-mouse-pointer-click:{ .lg .middle } **[Quickstart in the Studio](quickstart.md)**

    Start the Studio with one command, and build your first flow in the browser.

-   :lucide-terminal:{ .lg .middle } **[Quickstart on a laptop](quickstart-cli.md)**

    Create a project folder and build it with the command line. No server needed.

-   :lucide-git-compare:{ .lg .middle } **[Coming from KNIME](guides/coming-from-knime.md)**

    Find the counterpart of each node, and run pipelines on a schedule.

-   :lucide-sheet:{ .lg .middle } **[Coming from Excel](guides/coming-from-excel.md)**

    Turn a workbook that you update by hand into a flow.

</div>

## Learn the concepts

<div class="grid cards" markdown>

-   :lucide-folder-git-2:{ .lg .middle } **[Projects](concepts/projects.md)**

    See which files make up a project and what each one is for.

-   :lucide-workflow:{ .lg .middle } **[Flows and nodes](concepts/flows-and-nodes.md)**

    Learn what datasets and transforms are and how ports connect them.

-   :lucide-fingerprint:{ .lg .middle } **[Snapshots and builds](concepts/snapshots.md)**

    Understand why a build skips work that is already done.

-   :lucide-git-branch:{ .lg .middle } **[Branches and environments](concepts/environments.md)**

    Work on a branch without touching production data.

</div>

## Explore the product

<div class="grid cards" markdown>

-   :lucide-pencil-ruler:{ .lg .middle } **[Build flows](build/edit-flows.md)**

    Edit a flow on the canvas, in forms, or as YAML.

-   :lucide-circle-check-big:{ .lg .middle } **[Check your data](build/checks.md)**

    Stop bad data before it reaches the transforms that read it.

-   :lucide-chart-column:{ .lg .middle } **[Explore data](operate/explore-data.md)**

    Filter rows, draw charts, find correlations, and query every dataset with SQL.

-   :lucide-brain-circuit:{ .lg .middle } **[Train models](models/train.md)**

    Compare algorithms, evaluate the best one, and keep its versions.

-   :lucide-play:{ .lg .middle } **[Run and publish](operate/builds.md)**

    Plan a build, review a branch, and publish it to production.

-   :lucide-server:{ .lg .middle } **[Self-host](self-hosting/docker-compose.md)**

    Run datenstrecke on your own server with Docker Compose, or [on Kubernetes](self-hosting/kubernetes.md).

-   :lucide-book-open:{ .lg .middle } **[Reference](reference/transforms.md)**

    Look up every field of every dataset, transform, op, check, and command.

</div>
