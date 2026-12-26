---
title: "Quickstart on a laptop"
description: "Create a project folder and build it with the command line, without a server."
---

The engine of datenstrecke needs no server.
The `datenstrecke` command reads a project folder, plans a build, and keeps the snapshots in a `.datenstrecke` folder next to your files.
This quickstart creates the churn example with its demo data and builds it.

## Before you begin

Install the following tools:

- [uv](https://docs.astral.sh/uv/), which installs Python and the dependencies
- [git](https://git-scm.com), to clone the repository

## Create a project

1. Clone the repository and go to its folder:

    ```bash
    git clone https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
    ```

1. Create the churn example in a folder next to the repository:

    ```bash
    uv run datenstrecke init ../churn --template churn
    ```

    The command writes the project files and seeds `data/lake` with 5,000 synthetic customers and their events.

1. Go to the project folder:

    ```bash
    cd ../churn
    ```

## Check and plan

1. Check the project:

    ```bash
    uv run datenstrecke check
    ```

    The check validates the files, the references between nodes, the expressions, and the schema of every node. It reads no data.

    ```text
    ok     11 nodes in 2 flows
    ```

1. Ask what a build would do:

    ```bash
    uv run datenstrecke plan
    ```

    Each line of the plan shows the action, the node, its fingerprint, and the reason:

    ```text
      inline customers          22947cadb2ce  not materialized
      inline events             bc4cee824508  not materialized
      build  activity           b37ce067be85  never built
      build  features           a0d5383ef01f  never built
      ...
    ```

    The two sources are `inline`, because the engine scans their files in place and stores no copy.

## Build

1. Build everything:

    ```bash
    uv run datenstrecke build
    ```

    The command prints one line for each node, with the number of rows that it wrote. A check that fails is listed under its node.

    ```text
      built  activity           b37ce067be85  rows=4,829
      built  features           a0d5383ef01f  rows=5,000
      ...
    ```

1. Build again:

    ```bash
    uv run datenstrecke build
    ```

    The second build computes nothing. Every node is reused, because its snapshot is current:

    ```text
      reuse  activity           b37ce067be85  current
      reuse  features           a0d5383ef01f  current
      ...
      keep   churn_model        01ca523c3e05  rebuilt only on request
    ```

1. Look at the first rows of a node:

    ```bash
    uv run datenstrecke preview features
    ```

## Change something

1. Open `flows/features.yaml` in an editor and add a filter as the first op of the `features` node:

    ```yaml title="flows/features.yaml"
      features:
        type: query
        input: customers
        ops:
          - filter: country = 'DE'
          - join: {with: activity, on: [customer_id], how: left}
    ```

1. Ask for the plan again:

    ```bash
    uv run datenstrecke plan
    ```

    The plan rebuilds `features` because its definition changed, and the nodes after it because their input changed. It reuses `activity`. It keeps `churn_model`, because a model is retrained only on request:

    ```text
      reuse  activity           b37ce067be85  current
      build  features           4823b9ab7f25  definition changed
      build  features_binned    cc2d4e61e065  upstream rebuilt: features
      ...
      keep   churn_model        01ca523c3e05  rebuilt only on request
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
- See [Write a Python step](build/python-steps.md) to add your own code to a flow.
