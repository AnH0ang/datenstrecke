---
title: "Quickstart on a laptop"
description: "Create a project folder and build it with the command line, without a server."
---

The engine of datenstrecke needs no server.
The `datenstrecke` command reads a project folder, plans a build, and keeps the snapshots in a `.datenstrecke` folder next to your files.
This quickstart creates the churn example with its demo data and builds it.

## Before you begin

Install [uv](https://docs.astral.sh/uv/). It downloads datenstrecke from [PyPI](https://pypi.org/project/datenstrecke/) and installs Python and the dependencies.
The package runs on Linux, on macOS with Apple silicon, and on Windows with x64.

## Create a project

1. Create the churn example in a new folder:

    ```bash
    uvx datenstrecke init churn --template churn
    ```

    The command writes the project files and seeds `data/lake` with 5,000 synthetic customers and their events.

1. Go to the project folder:

    ```bash
    cd churn
    ```

## Check and plan

1. Check the project:

    ```bash
    uv run datenstrecke check
    ```

    The check validates the files, the inputs and outputs of every transform, the expressions, and the schema of every dataset. It reads no data.

    ```text
    ok      11 datasets and 8 transforms in 2 flows
    ```

1. Ask what a build would do:

    ```bash
    uv run datenstrecke plan
    ```

    Each line of the plan is one step. It shows the action, the name, the fingerprint, and the reason:

    ```text
      inline customers          00a60a83a981  read in place
      inline events             779b645f3bfb  read in place
      build  summarize_activity 8ceff173a5a9  never built
      build  join_features      05acf02e6948  never built
      build  bin_recency        09240c190b63  never built
      build  rate_by_plan       75ca55b2a550  never built
      build  split_customers    ff8de573ace1  never built
      build  train_churn        c9161b0fedda  never built
      build  evaluate_churn     6552e1ed4f91  never built
      build  score_customers    fa5dfc53bbef  never built
    ```

    A step is a transform, which writes the datasets in its outputs, or the read of a dataset from its connection. The datasets `customers` and `events` are `inline`, because the engine scans their files in place and stores no copy.

## Build

1. Build everything:

    ```bash
    uv run datenstrecke build
    ```

    The command prints one line for each step, with the number of rows that it wrote. A check that fails is listed under its step.

    ```text
      inline customers          00a60a83a981  read in place
      inline events             779b645f3bfb  read in place
      built  summarize_activity 8ceff173a5a9  rows=4823
      built  join_features      05acf02e6948  rows=5000
      ...
    ```

1. Build again:

    ```bash
    uv run datenstrecke build
    ```

    The second build computes nothing. Every transform reuses its snapshots, because they are current, and the model is kept:

    ```text
      inline customers          00a60a83a981  read in place
      inline events             779b645f3bfb  read in place
      reuse  summarize_activity 8ceff173a5a9  current
      reuse  join_features      05acf02e6948  current
      reuse  bin_recency        09240c190b63  current
      reuse  rate_by_plan       75ca55b2a550  current
      reuse  split_customers    ff8de573ace1  current
      keep   train_churn        c9161b0fedda  rebuilt only on request
      reuse  evaluate_churn     6552e1ed4f91  current
      reuse  score_customers    fa5dfc53bbef  current
    ```

1. Look at the first rows of a dataset:

    ```bash
    uv run datenstrecke preview features
    ```

## Change something

1. Open `flows/features.yaml` in an editor and add a filter as the first op of the `join_features` transform:

    ```yaml title="flows/features.yaml"
      join_features:
        type: query
        inputs: {data: customers, activity: activity}
        outputs: {data: features}
        ops:
          - filter: country = 'DE'
          - join: {with: activity, on: [customer_id], how: left}
    ```

1. Ask for the plan again:

    ```bash
    uv run datenstrecke plan
    ```

    The plan runs `join_features` again because its definition changed, and the transforms after it because a dataset that they read changed. It reuses `summarize_activity`. It keeps `train_churn`, because a model is retrained only on request:

    ```text
      inline customers          00a60a83a981  read in place
      inline events             779b645f3bfb  read in place
      reuse  summarize_activity 8ceff173a5a9  current
      build  join_features      c3e8be9257c0  definition changed
      build  bin_recency        480110e875cf  upstream rebuilt: features
      build  rate_by_plan       e371dc963db6  upstream rebuilt: features
      build  split_customers    7aa2bdfd16fa  upstream rebuilt: features_binned
      keep   train_churn        c9161b0fedda  rebuilt only on request
      build  evaluate_churn     a9b3f4d646d8  upstream rebuilt: churn_test
      build  score_customers    8c95e7d27ccc  upstream rebuilt: features_binned
    ```

1. Run the flow tests of the project:

    ```bash
    uv run datenstrecke test
    ```

## Send the project to a server

If you have a datenstrecke server, you can commit the folder to a branch there and build it remotely.

1. In the Studio, create a [personal token](manage/tokens.md) for the project.
1. Set the address of the server and the token:

    ```bash
    export DATENSTRECKE_URL=https://datenstrecke.example.com
    export DATENSTRECKE_TOKEN=dst_...
    ```

1. Commit the folder to a branch:

    ```bash
    uv run datenstrecke push my-branch -m "Keep German customers only"
    ```

1. Start the build on the server:

    ```bash
    uv run datenstrecke build --remote --env my-branch
    ```

## What's next

- See the [command-line reference](reference/cli.md) for every command and option.
- See [Projects](concepts/projects.md) for the layout of the folder that you created.
- See [Write a Python transform](build/python-steps.md) to add your own code to a flow.
- See [Example projects](examples.md) for a larger example that uses every feature.
