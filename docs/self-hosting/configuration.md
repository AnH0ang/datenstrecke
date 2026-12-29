---
title: "Configuration"
description: "The environment variables that configure an installation, with their defaults."
---

An installation is configured through the `.env` file next to `docker-compose.yml`.
Docker Compose reads the file and passes each value to the services that need it.
After you change a value, run `docker compose up -d` to apply it.

On Kubernetes, the same variables go under `config` in the values of the Helm chart, and the secret ones into a Secret. See [Deploy on Kubernetes](kubernetes.md). The host and the trusted proxies have values of their own there.

## Required

The stack doesn't start without these two values. Fill them with random ones, such as the output of `openssl rand -hex 24`.

| Variable | Description |
| --- | --- |
| `DJANGO_SECRET_KEY` | Signs sessions, and encrypts the secrets of connections, language models, channels, and git remotes. |
| `POSTGRES_PASSWORD` | The password of the PostgreSQL superuser, which the services use. Use only letters and digits, because it becomes part of a URL. |

## Encryption

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_ENCRYPTION_KEYS` | `datenstrecke` | Goes into the encryption of stored secrets, together with `DJANGO_SECRET_KEY`. A comma-separated list: the first key encrypts, and all keys decrypt. |

You can leave the default, because the strength of the encryption comes from `DJANGO_SECRET_KEY`.
To rotate the encryption key, put a new key first and keep the old ones after it, including the default:

```bash title=".env"
DATENSTRECKE_ENCRYPTION_KEYS=new-key,datenstrecke
```

!!! warning

    Stored secrets can be read only with the same `DJANGO_SECRET_KEY` and a key from `DATENSTRECKE_ENCRYPTION_KEYS` that encrypted them. If you change `DJANGO_SECRET_KEY` or lose either value, enter the secrets of every connection, language model, channel, and git remote again.

## Host

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_HOST` | `localhost` | The public hostname. The proxy gets a TLS certificate for it, and the links in [notifications](../operate/notifications.md) lead to it. |
| `DATENSTRECKE_TRUSTED_PROXIES` | `127.0.0.1/32` | The address ranges of your own proxies in front of the stack, separated by spaces. The proxy of the stack trusts the client address and the scheme that they forward. Name no range that people come from, because the limit on tries to sign in counts for each client address. |
| `DATENSTRECKE_PROXY_HOPS` | `2` | How many proxies a request passes at most, with the one of the stack. The limits on tries count the client in front of them. The default fits an installation without a proxy of your own and one with a single proxy in front. Set it to `3` if there are two in a row, such as a content delivery network and a load balancer. With a number that's too high, a client can make its address up. |

## Storage

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_STORE` | A Docker volume | Where snapshots are kept, as an fsspec URL such as `s3://bucket/prefix`. |

## Sign-in

| Variable | Default | Description |
| --- | --- | --- |
| `OIDC_SERVER_URL` | | The address of the identity provider. An empty value turns single sign-on off. |
| `OIDC_CLIENT_ID` | | The client ID of the application that you registered with the identity provider. |
| `OIDC_CLIENT_SECRET` | | The client secret of that application. |
| `OIDC_NAME` | `Single sign-on` | The name on the sign-in button. |
| `OIDC_EMAIL_VERIFIED` | `false` | Whether to trust every email address of the provider. Set it to `true` for a provider that doesn't send the `email_verified` claim, or says `false` for everybody, if people can't choose their own address there. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | | The keys of your application at Google. An empty client ID turns the button off. |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | | The same for GitHub. |
| `GITLAB_CLIENT_ID`, `GITLAB_CLIENT_SECRET` | | The same for gitlab.com. |
| `DATENSTRECKE_PASSWORD_SIGN_IN` | `false` | Whether people can sign in with an email address and a password. Without any provider, anyone can then sign up. |
| `DATENSTRECKE_ADMIN_EMAIL` | | The email address of the first administrator. The person with this address gets the `instance-admin` role. |
| `DATENSTRECKE_ADMIN_PASSWORD` | | The password of the first administrator. It's used only with password sign-in. |

See [Sign-in](sign-in.md) for how these values work together.

## Email

[Notifications](../operate/notifications.md) by email need a mail server. The API and the workers connect to it.

| Variable | Default | Description |
| --- | --- | --- |
| `SMTP_HOST` | | The address of the mail server. An empty value turns email off. |
| `SMTP_PORT` | `587` | The port of the mail server. |
| `SMTP_SECURITY` | `starttls` | How the connection is encrypted: `starttls`, `tls` for a server that expects encryption from the start, usually on port 465, or `none`. |
| `SMTP_USER` | | The user name. Leave it empty for a server without a sign-in. |
| `SMTP_PASSWORD` | | The password of that user. |
| `SMTP_FROM` | `datenstrecke@` and `DATENSTRECKE_HOST` | The address that messages come from. Many servers accept only addresses of their own domain. |

To check the values, add a channel of the kind **E-mail** to a project and click **Test**.

## Assistant

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_LANGUAGE_MODEL_HOSTS` | | The hosts that projects may connect a language model at, separated by commas, such as `api.openai.com,ollama`. An empty value allows every host that the API can reach, also in your network. |
| `DATENSTRECKE_ASSISTANT_ANSWERS` | `6` | How many answers each of the two processes of the API writes at the same time. Each one holds 1 of 16 threads while the model writes. Whoever asks for one more is told to try again. |

See [Build with the assistant](../build/assistant.md).

## Usage data of MLflow

By default, MLflow sends anonymous data on how it's used to its developers. datenstrecke turns that off for the MLflow server, for the API and the workers, and for the models that it trains on the command line.

| Variable | Default | Description |
| --- | --- | --- |
| `MLFLOW_DISABLE_TELEMETRY` | `true` | Whether MLflow keeps this data to itself. Set it to `false` to send the data. On the command line, set it in your shell. |

The [documentation of MLflow](https://mlflow.org/docs/latest/community/usage-tracking/) lists what the data holds.

## Development

These variables matter for the development stack that `just dev` starts:

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_PORT` | `8080` | The local port of the Studio when you start the stack with `PORTLESS=0`. |
| `COMPOSE_PROJECT_NAME` | `datenstrecke` | The name of the Compose project. Set it to run two stacks side by side. |
| `DJANGO_DEBUG` | `false` | Turns on the debug mode of the API. The development stack sets it. Never set it in production. |

## Related pages

- See [Deploy with Docker Compose](docker-compose.md) or [Deploy on Kubernetes](kubernetes.md) for the steps of an installation.
- See [Sign-in](sign-in.md) to connect an identity provider, or Google, GitHub, and GitLab.
