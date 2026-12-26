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
