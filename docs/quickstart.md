---
title: "Quickstart in the Studio"
description: "Start the stack, create the example project, and build a flow that trains a churn model."
---

This quickstart takes you from an empty machine to a trained model in the Studio, the web app of datenstrecke.
It uses the churn example, which comes with demo data.

## Before you begin

Install the following tools:

- [Docker](https://docs.docker.com/get-docker/), with Docker Compose 5.3 or newer
- [mise](https://mise.jdx.dev), which installs the remaining tools at the pinned versions, such as Rust, Node.js, and uv
- A C compiler, such as the one of the Xcode command line tools on macOS or the packages `build-essential`, `cmake`, and `perl` on Debian and Ubuntu
- [git](https://git-scm.com), to clone the repository

## Start the stack

1. Clone the repository and go to its folder:

    ```bash
    git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
    ```

1. Install the tools and dependencies:

    ```bash
    mise install && just install
    ```

    The second command also writes a `.env` file with random secrets and the account of the first administrator.

1. Start the stack with live reload:

    ```bash
    PORTLESS=0 just dev
    ```

    PostgreSQL, Redis, MLflow, and the proxy run in Docker, and the server runs on your machine. The first start compiles the server, which takes some minutes.

    The Studio answers at `http://localhost:8080`. To use another port, set `DATENSTRECKE_PORT` in `.env`.

!!! note

    Without `PORTLESS=0`, the stack starts behind [portless](https://portless.sh) at `http://studio.<project>.localhost:1355`, so that several stacks can run side by side. The command prints the address.

## Sign in

1. Open `http://localhost:8080` in a browser.
1. Enter the values of `DATENSTRECKE_ADMIN_EMAIL` and `DATENSTRECKE_ADMIN_PASSWORD` from the `.env` file.
1. Click **Sign in**.

![The sign-in page with a field for the email address and a field for the password](images/sign-in.png)

## Create the example project

1. On the **Projects** page, click **New project**.
1. Select **Example**, and keep **Churn** selected under **Which example**.
1. In the **Key** field, enter `churn`.

    The key is part of every address of the project and can't change later.

1. Optional: In the **Description** field, enter what the project is for.
1. Click **Create project**.

![The New project dialog with Example and Churn selected and the key churn entered](images/new-project.png)

The Studio creates the project and opens its flow on a new branch named `first-steps`.
The `main` branch is read-only, so every project opens on a branch where you can start to work.

## Build the flow

The canvas shows two flows, `features` and `model`. Each one holds datasets, which are the results, and transforms, which make them. Nothing is built yet, so the datasets that the transforms write are stale: they have no snapshot that matches their definition.

1. Click **Build**.

    The Studio shows the plan before anything runs. Each line names a step, what happens to it, and why. A step is a transform with the datasets that it writes.

    ![The plan dialog, which lists the steps of the build with the action build and the reason never built](images/build-plan.png)

1. Click the button that starts the build. Its label says how much there is to build.
1. In the message that appears, click **Open run**.

The run page shows each step as it runs. The first build takes about a minute, most of it for training the model.

![The page of a succeeded run with a timeline of its steps and the details of the selected step](images/run-detail.png)

## Look at the results

After the run succeeds, look at what it produced:

- To see the rows, the schema, and the statistics of each dataset, click **Datasets** in the sidebar, and then click `features`.
- To see the metrics and the curves of the model, click **Models**, click `churn_model`, and then click the **Evaluation** tab.
- To see which checks ran, click **Checks**.

![The Evaluation tab of the churn_model page with seven metrics, a ROC curve, and a calibration curve](images/model-evaluation.png)

## Build again

Click **Flow** in the sidebar, and then click **Build** again.
The button in the plan now reads **Everything is current**, because no definition and no input file changed. This is the central promise of datenstrecke: a build does only the work that is missing.

## What's next

- See [Flows and nodes](concepts/flows-and-nodes.md) to understand what you built.
- See [Edit a flow](build/edit-flows.md) to change the example on the canvas.
- See [Review and publish a branch](operate/publish.md) to bring your branch to production.
- See [Quickstart on a laptop](quickstart-cli.md) to build the same project without a server.
- See [Example projects](examples.md) for a larger example that uses every feature.
