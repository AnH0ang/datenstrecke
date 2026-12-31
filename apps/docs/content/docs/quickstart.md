---
title: "Quickstart in the Studio"
description: "Start the stack, create the example project, and build a flow that trains a churn model."
icon: MousePointerClick
---

This quickstart takes you from an empty computer to a trained model in the Studio, the web app of datenstrecke.
It uses the churn example, which comes with demo data.

## Before you begin

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose 5.3 or newer. To see the version, run `docker compose version`. An older one stops with an error about `pre_start`.

| | On an Apple M2 Pro, with version 0.4.0 |
| --- | --- |
| Download | 1.3 GB |
| First start, after the download | Less than a minute |
| Memory | 1.6 GB after the start, and 2.3 GB at most while this example is built |
| Disk | 8 GB, with this example |

## 1. Start the stack

1. Run this command in a terminal. On Windows, use a terminal of [WSL](https://learn.microsoft.com/windows/wsl/):

    ```bash
    curl -fL https://github.com/AnH0ang/datenstrecke/releases/latest/download/docker-compose.local.yml | docker compose -f - up -d --wait
    ```

    It downloads the images and starts all services. It's done when the command line comes back.

1. Open <http://localhost:8080> in a browser.

If another program uses port 8080, choose a different one by writing `DATENSTRECKE_PORT=8090` in front of `docker compose`.

:::warning

This stack is for your own computer. It answers only there, because its passwords are the same for everybody. For a server, see [Deploy with Docker Compose](self-hosting/docker-compose.md).

:::

## 2. Sign in

1. In the **E-mail** field, enter `admin@example.com`.
1. In the **Password** field, enter `datenstrecke`.
1. Click **Sign in**.

![The sign-in page with a field for the email address and a field for the password](images/sign-in.png)

As long as you have no project, a welcome page shows the ways to start:

![The welcome page with three ways to start: the demo project, an empty project for your own data, and a git repository](images/welcome.png)

:::tip[In a hurry?]

Click **Open the demo**. You get the same project, already being built, with a [guide through its features](examples.md#look-around-in-the-demo-project). To build it yourself, go on here.

:::

## 3. Create the example project

1. Click **See all examples**. If you already have a project, click **New project** on the **Projects** page, and then select **Example**.
1. Keep **Churn** selected under **Which example**.
1. In the **Key** field, enter `churn`.

    The key is part of every address of the project and can't change later.

1. Optional: In the **Description** field, enter what the project is for.
1. Click **Create project**.

![The New project dialog with Example and Churn selected and the key churn entered](images/new-project.png)

The Studio creates the project and opens its flow on a new branch named `first-steps`.
The `main` branch is read-only, so every project opens on a branch where you can start to work.

## 4. Build the flow

The canvas shows two flows, `features` and `model`. Each one holds datasets, which are the results, and transforms, which make them. Nothing is built yet, so the datasets that the transforms write are stale: they have no snapshot that matches their definition.

1. Click **Build**.

    The Studio shows the plan before anything runs. Each line names a step, what happens to it, and why. A step is a transform with the datasets that it writes.

    ![The plan dialog, which lists the steps of the build with the action build and the reason never built](images/build-plan.png)

1. Click the button that starts the build. Its label says how much there is to build.
1. In the message that appears, click **Open run**.

The run page shows each step as it runs. The first build takes about a minute, most of it for training the model.

![The page of a succeeded run with a timeline of its steps and the details of the selected step](images/run-detail.png)

## 5. Look at the results

After the run succeeds, look at what it produced:

- To see the rows, the schema, and the statistics of each dataset, click **Datasets** in the sidebar, and then click `features`.
- To see the metrics and the curves of the model, click **Models**, click `churn_model`, and then click the **Evaluation** tab.
- To see which checks ran, click **Checks**.

![The Evaluation tab of the churn_model page with a slider for the threshold and the metrics at it, the confusion matrix, and the ROC curve](images/model-evaluation.png)

## 6. Build again

Click **Flow** in the sidebar, and then click **Build** again.
The button in the plan now reads **Everything is current**, because no definition and no input file changed. This is the central promise of datenstrecke: a build does only the work that is missing.

## 7. Stop the stack

The stack has the name `datenstrecke-local`. These commands work in every folder:

| Command | What it does |
| --- | --- |
| `docker compose -p datenstrecke-local stop` | Stops the stack. Your projects stay |
| `docker compose -p datenstrecke-local start` | Starts it again |
| `docker compose -p datenstrecke-local down --volumes` | Removes it with every project in it |

To update, run the command from [Start the stack](#start-the-stack) again. It takes the newest release. If you skipped a minor version, such as from 0.5 to 0.7, install the ones between first: replace `latest/download` in the address with `download/` and the tag, such as `download/v0.6.0`.

## What's next

- See [Coming from KNIME](guides/coming-from-knime.md) or [Coming from Excel](guides/coming-from-excel.md) if you know one of them.
- See [Flows and nodes](concepts/flows-and-nodes.md) to understand what you built.
- See [Edit a flow](build/edit-flows.mdx) to change the example on the canvas.
- See [Review and publish a branch](operate/publish.md) to bring your branch to production.
- See [Quickstart on a laptop](quickstart-cli.md) to build the same project without a server.
- See [Example projects](examples.md) for a larger example that uses every feature.
