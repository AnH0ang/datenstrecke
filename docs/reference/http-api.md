---
title: "HTTP API"
description: "Call the API of a datenstrecke server: where its schema is, how to authenticate, and how requests are shaped."
---

Everything that the Studio and the command line do goes through the HTTP API of the server.
You can call the same API from a script or from CI.

All paths on this page are relative to `/api/v1`, such as `https://datenstrecke.example.com/api/v1/projects`.

## Schema

Your installation describes its API with OpenAPI at `/openapi.yaml`. The same file is in the repository as [`resources/openapi.yaml`](https://github.com/AnH0ang/datenstrecke/blob/main/resources/openapi.yaml).
It lists every operation with its parameters, its body, and its answer. Load it into a tool such as Postman, or generate a client from it.

An installation itself serves the JSON Schemas of the project files, which need no sign-in:

| Address | Describes |
| --- | --- |
| `/schema/flow.json` | A flow file |
| `/schema/manifest.json` | The [manifest](manifest.md) |
| `/schema/check.json` | A [check](checks.md) of a dataset |
| `/schema/connection.json` | The settings of a [connection](connections.md) |

## Authenticate

Send a [token](../manage/tokens.md) as a bearer token:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs?env=prod"
```

A token works in the project that it was created for and carries the scopes that were chosen for it. Each operation needs a scope. If the token doesn't have it, the answer has the status code 403 and names the scope. See [Scopes](scopes.md).

## How requests are shaped

The API follows a few rules:

- **An address names a thing, and the method says what happens to it.** `GET /projects/churn/runs` lists the runs of a project, `POST /projects/churn/runs` creates one, `GET /projects/churn/runs/RUN` reads one, and `DELETE /projects/churn/branches/BRANCH` deletes a branch. `PUT` replaces something or creates it under the name in the address, and `PATCH` changes parts of it.
- **Questions with a body are `POST` requests too.** `POST /projects/churn/plans` plans a build, and `POST /projects/churn/queries` runs an SQL query. They change nothing.
- **JSON in and out.** Send a body as JSON with the header `Content-Type: application/json`. A file is uploaded as `multipart/form-data`.
- **The environment is a query parameter.** Operations that depend on the environment need `env`, such as `?env=prod`. Operations that read files take `ref`, the name of a branch or a commit.
- **Success has a status code.** `200` comes with an answer, `201` with the thing that was created, and `204` without a body.

### Lists with pages

The runs of a project and the entries of the audit log come in pages, the newest first. Set the size of a page with `limit`, from 1 to 200. The default is 50.

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs?env=prod&limit=20"
```

| Field | Description |
| --- | --- |
| `data` | The entries of the page. |
| `next_cursor` | Where the next page starts, or `null` on the last page. To get it, send the same request with `cursor` set to this value. |
| `prev_cursor` | The same for the previous page. |

Other lists come as a whole, in a field with the name of what they hold, such as `projects` or `branches`.

## Start a build

The `targets` of a build are datasets. The name of a transform or of a flow file also works. With a plus at its end, as in `customers+`, a target also stands for everything that comes from it. An empty list stands for everything that is stale.
The following request builds everything that is stale in `prod`:

```bash
curl --request POST \
  --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  --header "Content-Type: application/json" \
  --data '{"targets": [], "force": false, "params": {}, "run_date": null}' \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs?env=prod"
```

The request needs the scopes `flow:run` and `connection:use`. All fields of the body are optional. To also run something that runs only on request, such as the training of a model, name it in `include`.

The answer is the run. Among other fields, it has its ID and its state:

```json
{
  "id": "01a2b2a0-4649-72b8-acea-517a6fcb6940",
  "environment": "prod",
  "targets": [],
  "status": "queued",
  "starter": "ci"
}
```

To follow the run, read it until its state is `succeeded`, `failed`, or `cancelled`:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs/01a2b2a0-4649-72b8-acea-517a6fcb6940?env=prod"
```

## Datasets, transforms, and steps

A flow has datasets and transforms, and a build works in steps. The answers of the API keep the three apart.

### Lists of nodes

Two operations list the nodes of a project: `GET /projects/PROJECT/graph` reads them from the files of a branch, and `GET /projects/PROJECT/nodes` adds what an environment holds for them.
Both answer with `nodes`, a list that holds datasets and transforms. Each entry says what it is:

| Field | For a dataset | For a transform |
| --- | --- | --- |
| `node` | Its name. | Its name. |
| `role` | `dataset` | `transform` |
| `type` | The type of the transform that writes it, or `input` if it's read from its connection. | Its type. |
| `kind` | `table`, `model`, or `evaluation`. | Empty. |

In the answer of `GET /projects/PROJECT/nodes`, a dataset also has its `snapshot`, its `checks` with their results, the `transform` that writes it, and its `connection`. A transform has its `outputs`, the datasets that it writes.

Snapshots, check results, and approvals belong to datasets. `GET /projects/PROJECT/nodes/NODE` therefore answers for a dataset and with the status code 404 for a transform, and the address of an approval, `/projects/PROJECT/runs/RUN/approvals/NODE`, names the dataset that waits.

### Steps

A plan and a run hold steps. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.
`POST /projects/PROJECT/plans` answers with `steps`, and `GET /projects/PROJECT/runs/RUN` lists the steps of the run under `nodes`. A step of a plan looks like this:

```json
{
  "node": "split_customers",
  "type": "split",
  "outputs": ["churn_train", "churn_test"],
  "action": "build",
  "reason": "never built",
  "fingerprint": "ff8de573ace1",
  "needs": ["bin_recency"],
  "settled": false,
  "pool": "default",
  "usual_duration": null
}
```

| Field | Description |
| --- | --- |
| `node` | The name of the step: the transform, or the dataset that is read. |
| `type` | The type of the transform, or `input` for a read. |
| `outputs` | The datasets of the step. They become current together. |
| `needs` | The steps that must finish first. |

In a run, a step also has its `status`, its `attempts`, its `rows`, and its `error`. The log of a run is read per step, with the `node` parameter of `GET /projects/PROJECT/runs/RUN/logs`. The `checks` of a run name the dataset of each result in `node`.

### The check

`POST /projects/PROJECT/checks` validates the files of an environment, with unsaved text in `overrides` if you send some. Its answer has four parts:

| Field | Holds |
| --- | --- |
| `diagnostics` | The problems, each with its file, its line, and the dataset or the transform that it's about. |
| `schemas` | The columns and types of each table, by dataset. |
| `ops` | For each `query` transform: the schema before the first op and after each op. |
| `steps` | The state of each step, by the name of the step: its `outputs`, its `action`, its `reason`, and whether it's `settled`. |

## Errors

An error answers with an HTTP status code of 400 or greater and a body that says what is wrong:

```json
{
  "code": "behind_main",
  "message": "main has newer commits. Update the branch first",
  "details": []
}
```

| Field | Description |
| --- | --- |
| `code` | A stable code that a program can act on. |
| `message` | A sentence for a person. |
| `details` | More things that are wrong, such as each failed flow test. Each one has a `code`, a `message`, and a `subject`, which names the file or the dataset that it's about. |
| `errors` | Only for a body or a parameter that isn't valid: a mapping from each wrong field to a list of messages. |

A request with a wrong field gets an answer such as the following:

```json
{
  "code": "invalid",
  "message": "Name the environment",
  "errors": {
    "env": ["Name the environment"]
  }
}
```

| Status code | Meaning |
| --- | --- |
| `401` | The token is missing, unknown, expired, or revoked. The code is `unauthenticated`. |
| `403` | A scope is missing. The code is `forbidden`. |
| `404` | What the address names doesn't exist. |
| `409` | Somebody else was faster, such as with a commit to the same file. Read the newest state and try again. |
| `422` | A field isn't valid, or a rule of the project doesn't allow the request. |
| `429` | Too many requests in a short time. |
| `503` | Something that the server needs doesn't answer, such as a bucket or the runtime. |

## Related pages

- See [Tokens](../manage/tokens.md) to create a token.
- See the [command-line reference](cli.md) for `push` and `build --remote`, which use this API.
- See the [MCP server](mcp.md) to let an AI agent use this API.
