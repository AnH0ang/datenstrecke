---
title: "MCP server"
description: "Let an AI agent, such as Claude Code or Cursor, read, change, and build a project through the MCP server of datenstrecke."
---

The [Model Context Protocol](https://modelcontextprotocol.io) (MCP) gives an AI agent tools to work with.
`datenstrecke mcp` is an MCP server. With it, an agent can look at a project, answer questions about its data, try out and commit changes on a branch, build the branch, and find out why a build failed.

The MCP server runs on your machine, and the client that you use the agent in starts it.
It calls the [HTTP API](http-api.md) of your datenstrecke server with a token, so the agent can do what the scopes of the token allow, and everything that it changes is in the [audit log](../manage/audit-log.md).

## Before you begin

- Install [uv](https://docs.astral.sh/uv/), which downloads and runs the MCP server.
- Create a [token](../manage/tokens.md) for the project, with the [scopes](#choose-the-scopes) that the agent needs. A token works in one project. To work on two projects, add the MCP server twice, with two names and two tokens.

## Connect a client

Replace `https://datenstrecke.example.com` with the address of your server, and `dst_...` with the token.

=== "Claude Code"

    ```bash
    claude mcp add datenstrecke \
      --env DATENSTRECKE_URL=https://datenstrecke.example.com \
      --env DATENSTRECKE_TOKEN=dst_... \
      -- uvx --from "datenstrecke[mcp]" datenstrecke mcp
    ```

    To see whether the connection works, enter `/mcp` in a session.

=== "Claude Desktop and Cursor"

    Add the server to `claude_desktop_config.json` for Claude Desktop, or to `~/.cursor/mcp.json` for Cursor, and restart the app:

    ```json
    {
      "mcpServers": {
        "datenstrecke": {
          "command": "uvx",
          "args": [
            "--from",
            "datenstrecke[mcp]",
            "datenstrecke",
            "mcp"
          ],
          "env": {
            "DATENSTRECKE_URL": "https://datenstrecke.example.com",
            "DATENSTRECKE_TOKEN": "dst_..."
          }
        }
      }
    }
    ```

=== "From a checkout"

    In any client, use this command instead of `uvx`, with the path of your clone of the repository:

    ```bash
    uv run --project /path/to/datenstrecke --extra mcp datenstrecke mcp
    ```

The first start takes longer, because uv installs the dependencies.

!!! warning

    The configuration of the client holds the token in plain text. Don't commit it. If a token leaks, [revoke it](../manage/tokens.md#revoke-a-token).

## Choose the scopes

Every token needs `project:read`. Add what the agent should do:

| The agent should | Scopes |
| --- | --- |
| Look at flows, runs, datasets, and models, without seeing rows | `project:read`, `flow:read`, `run:read`, `dataset:read`, `model:read`, `connection:read` |
| See rows and run SQL queries | `dataset:preview` |
| Find files and tables in connections | `connection:use` |
| Change flows on a branch | `flow:write` |
| Change Python files and the code of `python` transforms | `code:write` |
| Build and run flow tests | `flow:run`, `connection:use` |
| Cancel runs | `run:cancel` |
| Publish a branch | `flow:publish` |
| Promote a version of a model | `model:promote` |

!!! warning

    What a tool answers goes to the provider of the AI model. With `dataset:preview`, that includes rows of your data. With `dataset:read`, it includes statistics, such as the smallest and the largest value of each column.

A token doesn't distinguish between environments, but a role does. To keep an agent away from `prod`, create a [service account](../manage/members.md#service-accounts), give it the `developer` role on branches only, and create the token for that account.

## Tools

The tools have the names of the operations of the API. Where the API takes an environment or a branch, a tool always takes a `branch`, and `main` stands for `prod`.

Read a project:

| Tool | What it does |
| --- | --- |
| `project_get` | Shows the project, its branches, the health of `prod`, and the [rules of the project](../build/assistant.md#give-the-project-rules) for agents. |
| `file_list`, `file_get` | List the files of a branch and read one. |
| `graph_get` | Shows the datasets and transforms, and how they connect. |
| `schema_get` | Explains the fields of flow files, the manifest, checks, and reports. |
| `connection_list`, `connection_browse` | Show the connections without their secrets, the files and tables in them, and the datasets that [other projects share](../operate/share-data.md). What another project has written about a dataset is cut, and marked as its words. |
| `dataset_list`, `dataset_get` | Show what a branch holds: snapshots, statistics, checks, metrics, and lineage. The list can be filtered by [owner, tag, and label](../operate/datasets.md#say-who-answers-for-a-dataset). |
| `model_get` | Compares the versions of a model. |
| `model_training_get`, `model_code_get` | Show how a version was trained: the candidates, the best trials, the metrics, what it found without a target, and the code. |
| `run_list`, `run_get`, `log_get` | Show runs, their steps, and their logs. |
| `plan_create` | Shows what a build would do, and why. |
| `change_get` | Shows the diff between a branch and `main`, and whether the project still waits for a person to approve it. |
| `test_run` | Runs the [flow tests](../build/flow-tests.md). |

[Explore the data](../operate/explore-data.md):

| Tool | What it does |
| --- | --- |
| `row_list` | Shows the rows of a dataset, filtered and sorted. |
| `query_run` | Runs an SQL query over all datasets of a branch. |
| `profile_get` | Computes the statistics of a dataset that has no snapshot. |
| `relation_list` | Shows how strongly the columns of a dataset go together. |

There is no tool for charts, because `query_run` gives an agent the same numbers.

[Compare a branch with `main`](../operate/compare-data.md#compare-a-branch-with-prod), once it's built:

| Tool | What it does |
| --- | --- |
| `data_change_list` | Lists the tables that hold something else on the branch than in `prod`, with their rows and the columns that are new, gone, or of another type. |
| `comparison_create` | Counts the rows of one table that were added, removed, and changed, and names the columns that differ, with the statistics that are not the same. |

Both need `dataset:read` on the branch and in `prod`. They show no rows, and at most 50 columns.

Work on a branch:

| Tool | What it does |
| --- | --- |
| `branch_create`, `branch_update` | Create a branch, and merge the newest `main` into it. |
| `check_run` | Validates a branch, also with flow files that aren't saved yet. Those need `flow:write`. |
| `preview_create` | Shows the first rows of a dataset or of what a transform would write, also with flow files that aren't saved yet. |
| `profile_run` | Shows the statistics of a preview, and suggests the next [ops](ops.md) for it. |
| `commit_create` | Saves files as one commit. |
| `model_notebook_create` | Saves the training code of a version of a model as a notebook. |
| `merge_request_set` | Describes the change for its reviewer. |

Change data or `prod`:

| Tool | What it does |
| --- | --- |
| `run_create`, `run_cancel` | Start and stop a build. |
| `branch_publish` | Merges a branch into `main`. The server refuses it as it does in the Studio, for example if a [certified dataset](../operate/publish.md#certified-datasets) loses a column. |
| `model_pointer_move` | Makes a version of a model the current one. |

Each tool tells the client whether it only reads, and whether it can change something for good. Many clients use this to decide when they ask you first.

A project can have rules for agents in a file `AGENTS.md`. `project_get` hands them over, up to 10,000 characters, because it's the tool that an agent calls first. They say how the project names and builds things, and allow nothing that the token doesn't.

An agent can't decide [approvals](../operate/approvals.md) or [approve a branch](../operate/publish.md#ask-for-a-second-person), because both wait for a person. There are also no tools for members, tokens, the secrets of connections, and the deletion of projects.

## Troubleshoot

| Message | What to do |
| --- | --- |
| `Missing scope ...` | Create a token with this scope. If you don't have the scope yourself, ask an admin of the project. |
| `The token sees no project` | Create a token with the scope `project:read`. |
| `The token is unknown, expired or revoked` | Create a new token, and change it in the configuration of the client. |
| `Cannot reach ...` | Check `DATENSTRECKE_URL`, and whether the server runs. |
| `The interactive pool is offline` | Start the worker of the `interactive` pool. See [Pools](../self-hosting/pools.md). |

## Related pages

- See the [command-line reference](cli.md#mcp) for the options of `datenstrecke mcp`.
- See [Scopes](scopes.md) for the meaning of every scope.
- See [Review and publish a branch](../operate/publish.md) for what happens to the work of an agent.
