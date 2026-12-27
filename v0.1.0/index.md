datenstrecke builds data pipelines and machine learning models from files that you keep in git. You describe a pipeline as a flow of datasets and transforms in YAML, add Python where YAML isn't enough, and let the engine work out what to run.

[![The Studio with the flow of the churn example: datasets and transforms on the canvas, and the inspector of the selected node](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/flow-canvas.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/flow-canvas.png>)

Three ideas carry the rest of this documentation:

- **A project is a git repository.** It holds flows in YAML, Python functions, and marimo notebooks. The Studio, the command line, and a text editor all work on the same files.
- **A flow is a graph of datasets and transforms.** A dataset holds a result: a table, a model, or an evaluation. A transform reads datasets and writes datasets. The graph follows from the inputs and outputs that each transform names.
- **Every result is a snapshot.** The engine identifies a snapshot by a fingerprint of everything it was made from. A build runs only what changed, and a branch shares every snapshot that it didn't touch.

## Get started

- **[Quickstart in the Studio](<https://anh0ang.github.io/datenstrecke/v0.1.0/quickstart/index.md>)**

  Start the stack, create the example project, and build your first flow in the browser.
- **[Quickstart on a laptop](<https://anh0ang.github.io/datenstrecke/v0.1.0/quickstart-cli/index.md>)**

  Create a project folder and build it with the command line. No server needed.

## Learn the concepts

- **[Projects](<https://anh0ang.github.io/datenstrecke/v0.1.0/concepts/projects/index.md>)**

  See which files make up a project and what each one is for.
- **[Flows and nodes](<https://anh0ang.github.io/datenstrecke/v0.1.0/concepts/flows-and-nodes/index.md>)**

  Learn what datasets and transforms are and how ports connect them.
- **[Snapshots and builds](<https://anh0ang.github.io/datenstrecke/v0.1.0/concepts/snapshots/index.md>)**

  Understand why a build skips work that is already done.
- **[Branches and environments](<https://anh0ang.github.io/datenstrecke/v0.1.0/concepts/environments/index.md>)**

  Work on a branch without touching production data.

## Explore the product

- **[Build flows](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/edit-flows/index.md>)**

  Edit a flow on the canvas, in forms, or as YAML.
- **[Check your data](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/checks/index.md>)**

  Stop bad data before it reaches the transforms that read it.
- **[Train models](<https://anh0ang.github.io/datenstrecke/v0.1.0/models/train/index.md>)**

  Fit, evaluate, and version scikit-learn compatible models.
- **[Run and publish](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/builds/index.md>)**

  Plan a build, review a branch, and publish it to production.
- **[Self-host](<https://anh0ang.github.io/datenstrecke/v0.1.0/self-hosting/docker-compose/index.md>)**

  Run datenstrecke on your own server with Docker Compose.
- **[Reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/transforms/index.md>)**

  Look up every field of every dataset, transform, op, check, and command.
