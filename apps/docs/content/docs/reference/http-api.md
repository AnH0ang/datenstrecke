---
title: "HTTP API"
description: "Call the API of a datenstrecke server: where its schema is, how to authenticate, and how requests are shaped."
---

Everything that the Studio and the command line do goes through the HTTP API of the server.
You can call the same API from a script or from CI.

## Schema

Every installation serves an OpenAPI schema of its API at the following address:

```text
https://DATENSTRECKE_HOST/api/v1/schema/openapi.yaml
```

Replace `DATENSTRECKE_HOST` with the hostname of your installation.
The schema lists every operation with its parameters, its body, and its answer. Load it into a tool such as Postman, or generate a client from it.

All paths in the schema are relative to `/api/v1`.

The pages below **API operations** in the navigation show the same schema: what each operation takes, what it answers, and how to call it with curl, Python, or JavaScript. Start with the [list of projects](/docs/reference/api/projects/project_list) or [the start of a build](/docs/reference/api/runs/run_create). They describe the newest version, so an older installation can lack some of them. They leave out what only the Studio calls, such as signing in and the second factor.

## Authenticate

Send a [token](../manage/tokens.md) as a bearer token:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs?env=prod"
```

A token works in the project that it was created for and carries the scopes that were chosen for it. Each operation needs a scope. If the token doesn't have it, the answer has the status code 403. See [Scopes](scopes.md).

## How requests are shaped

The API follows a few rules:

- **One address per operation.** An operation that changes something is a `POST` request to an address that names it, such as `/projects/churn/build`. An operation that reads is a `GET` request.
- **JSON in and out.** Send a body as JSON with the header `Content-Type: application/json`.
- **The environment is a query parameter.** Operations that depend on the environment take `env`, such as `?env=prod`. Operations that read files take `ref`, the name of a branch.
- **Lists come in pages.** A list answers with `results` and with the addresses of the `next` and the `previous` page. Set the page size with `limit`, up to 200.

## Start a build

The `targets` of a build are datasets. The name of a transform or of a flow file also works. With a plus at its end, as in `customers+`, a target also stands for everything that comes from it. An empty list stands for everything that is stale.
The following request builds everything that is stale in `prod`:

```bash
curl --request POST \
  --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  --header "Content-Type: application/json" \
  --data '{"targets": [], "force": false, "params": {}, "run_date": null}' \
  "https://datenstrecke.example.com/api/v1/projects/churn/build?env=prod"
```

The answer holds the ID and the state of the run:

```json
{
  "id": "01a2b2a0-4649-72b8-acea-517a6fcb6940",
  "status": "queued"
}
```

To follow the run, read it until its state is `succeeded`, `failed`, or `cancelled`:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "https://datenstrecke.example.com/api/v1/projects/churn/runs/01a2b2a0-4649-72b8-acea-517a6fcb6940?env=prod"
```

To let another system start one fixed build without a token, use a [trigger with an address of its own](../operate/triggers.md#by-a-call-from-outside).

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

Both also give a dataset its `owner`, its `tags`, its label as `trust`, and `instead`, which names the replacement of a deprecated one.
In the answer of `GET /projects/PROJECT/nodes`, a dataset also has its [`max_age`](datasets.md#highest-age), and in `prod` it's `outdated` once its snapshot is older. It also has its `snapshot`, its `checks` with their results, the `transform` that writes it, and its `connection`. A transform has its `outputs`, the datasets that it writes.

Snapshots, check results, and approvals belong to datasets. `GET /projects/PROJECT/nodes/NODE` therefore answers for a dataset and with the status code 404 for a transform, and the address of an approval, `/projects/PROJECT/runs/RUN/approvals/NODE`, names the dataset that waits.

To find datasets, models, flows, and columns without knowing the project, use `GET /catalog/search?text=TEXT`. See [Search all projects](../operate/datasets.mdx#search-all-projects) for what the text can hold. A token finds only what is in its own project.

### Steps

A plan and a run hold steps. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.
`POST /projects/PROJECT/plan` answers with `steps`, and `GET /projects/PROJECT/runs/RUN` lists the steps of the run under `nodes`. A step of a plan looks like this:

```json
{
  "node": "split_customers",
  "type": "split",
  "outputs": ["churn_train", "churn_test"],
  "action": "build",
  "reason": "never built",
  "fingerprint": "7bfbe9557f6e",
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

`POST /projects/PROJECT/check` validates the files of an environment, with unsaved text in `overrides` if you send some. Its answer has four parts:

| Field | Holds |
| --- | --- |
| `diagnostics` | The problems, each with its file, its line, and the dataset or the transform that it's about. |
| `schemas` | The columns and types of each table, by dataset. |
| `ops` | For each `query` transform: the schema before the first op and after each op. |
| `steps` | The state of each step, by the name of the step: its `outputs`, its `action`, its `reason`, and whether it's `settled`. |

## Errors

An error answers with an HTTP status code of 400 or greater and a body that lists what is wrong:

```json
{
  "type": "client_error",
  "errors": [
    {
      "code": "authentication_failed",
      "detail": "The token is unknown, expired or revoked",
      "attr": null
    }
  ]
}
```

| Field | Description |
| --- | --- |
| `type` | The kind of error, such as `client_error` or `validation_error`. |
| `code` | A stable code that a program can act on. |
| `detail` | A sentence for a person. |
| `attr` | The field of the request that the error is about, if there is one. |

## Related pages

- See [Tokens](../manage/tokens.md) to create a token.
- See the [command-line reference](cli.md) for `push` and `build --remote`, which use this API.
- See the [MCP server](mcp.mdx) to let an AI agent use this API.
