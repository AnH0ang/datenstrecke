---
title: "Welcome to datenstrecke"
description: "Build Polars pipelines and machine learning models from files, in the browser or on a laptop."
---

datenstrecke builds data pipelines and machine learning models from files that you keep in git.
You describe a pipeline as a flow of nodes in YAML, add Python where YAML isn't enough, and let the engine work out what to run.

![The Studio with the flow of the churn example: eleven nodes from two sources to an export, and the inspector of the features node](images/flow-canvas.png)

Three ideas carry the rest of this documentation:

- **A project is a git repository.** It holds flows in YAML, Python steps, and marimo notebooks. The Studio, the command line, and a text editor all work on the same files.
- **A flow is a graph of nodes.** A node reads data, transforms it, trains a model, or writes a result. The graph follows from the references between the nodes, so you never draw an edge by hand.
- **Every result is a snapshot.** The engine identifies a snapshot by a fingerprint of everything it was made from. A build runs only what changed, and a branch shares every snapshot that it didn't touch.

## Get started

<div class="grid cards" markdown>

-   :lucide-mouse-pointer-click:{ .lg .middle } **[Quickstart in the Studio](quickstart.md)**

    Start the stack, create the example project, and build your first flow in the browser.

-   :lucide-terminal:{ .lg .middle } **[Quickstart on a laptop](quickstart-cli.md)**

    Create a project folder and build it with the command line. No server needed.

</div>

## Learn the concepts

<div class="grid cards" markdown>

-   :lucide-folder-git-2:{ .lg .middle } **[Projects](concepts/projects.md)**

    See which files make up a project and what each one is for.

-   :lucide-workflow:{ .lg .middle } **[Flows and nodes](concepts/flows-and-nodes.md)**

    Learn the nine node types and how references connect them.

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

    Stop bad data before it reaches the nodes that read it.

-   :lucide-brain-circuit:{ .lg .middle } **[Train models](models/train.md)**

    Fit, evaluate, and version scikit-learn compatible models.

-   :lucide-play:{ .lg .middle } **[Run and publish](operate/builds.md)**

    Plan a build, review a branch, and publish it to production.

-   :lucide-server:{ .lg .middle } **[Self-host](self-hosting/docker-compose.md)**

    Run datenstrecke on your own server with Docker Compose.

-   :lucide-book-open:{ .lg .middle } **[Reference](reference/nodes.md)**

    Look up every field of every node, op, check, and command.

</div>
