A token lets a program act in a project without a browser. The command line uses one to push files and to start builds on the server, and so does CI. A token works in one project, has an expiry date, and carries only the scopes that you choose.

## Create a personal token

1. Click your name in the lower-left corner, and then click **Account and tokens**.
2. Click **New token**.
3. Choose the project.
4. Enter a name that says where the token is used, such as `laptop`.
5. Choose when the token expires. A token lives for at most 365 days.
6. Under **Scopes**, select only what the token needs.
7. Click **Create token**.
8. Copy the token and keep it in a safe place, such as a password manager.

[![The New personal token panel with the project churn, the name laptop, an expiry of 90 days, and a list of scopes to choose from](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/token-new.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/token-new.png>)

> [!WARNING]
>
> The token is shown once. The server stores only a hash of it and can't show it again. If you lose a token, revoke it and create a new one.

A personal token never has more scopes than you. If your role changes, the token loses what you lost.

## Scopes for common tasks

| Task | Scopes |
| --- | --- |
| `datenstrecke push` with YAML files | `flow:read`, `flow:write` |
| `datenstrecke push` with Python files, code in flows, or dependencies | `flow:read`, `flow:write`, `code:write` |
| `datenstrecke build --remote` | `flow:run`, `connection:use` |

## Create a token for CI

For a system that isn't a person, use a service account, so that the token doesn't depend on somebody's account.

1. Go to **Settings** \> **Members**.
2. Under **Service accounts**, add an account and give it a role. See [Service accounts](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/members/index.md#service-accounts>).
3. In the row of the account, click **New token**.

## Use a token

The command line reads the address of the server and the token from two environment variables:

```bash
export DATENSTRECKE_URL=https://datenstrecke.example.com
export DATENSTRECKE_TOKEN=dst_...
```

With both set, `datenstrecke push` and `datenstrecke build --remote` work without further options.

To call the HTTP API yourself, send the token as a bearer token:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" \
  "$DATENSTRECKE_URL/api/v1/projects/churn/runs?env=prod"
```

Every token starts with `dst_`, which helps secret scanners to find one that was committed by mistake.

## Revoke a token

1. Go to **Account and tokens**, or to **Settings** \> **Members** for the token of a service account.
2. Click **Revoke** in the row of the token.

Everything that uses the token stops working at once.

## Related pages

- See the [command-line reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/cli/index.md>) for `push` and `build --remote`.
- See the [HTTP API](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/http-api/index.md>) for what a token can call.
- See [Scopes](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/scopes/index.md>) for the meaning of every scope.
