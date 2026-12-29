---
title: "Configuration"
description: "The environment variables that configure an installation, with their defaults."
---

An installation is configured through the `.env` file next to `docker-compose.yml`.
Docker Compose reads the file and passes each value to the services that need it.
After you change a value, run `docker compose up -d` to apply it.

On Kubernetes, the same variables go under `config` in the values of the Helm chart, and the secret ones into a Secret. See [Deploy on Kubernetes](kubernetes.md). The host and the trusted proxies have values of their own there.

## Required

The stack doesn't start without these two values:

| Variable | Description |
| --- | --- |
| `APP_KEY` | Encrypts sessions, and the secrets of connections, language models, channels, and git remotes. It's `base64:` followed by 32 random bytes in Base64. To make one, run `echo "base64:$(openssl rand -base64 32)"`. |
| `POSTGRES_PASSWORD` | The password of the PostgreSQL superuser, which the services use. Use only letters and digits, because it becomes part of a URL, such as the output of `openssl rand -hex 24`. |

## Encryption

| Variable | Default | Description |
| --- | --- | --- |
| `APP_PREVIOUS_KEYS` | | Earlier values of `APP_KEY`, separated by commas. The server encrypts with `APP_KEY` and decrypts with all keys. |

To change the key, move the old one to `APP_PREVIOUS_KEYS`:

```bash title=".env"
APP_KEY=base64:NEW_KEY
APP_PREVIOUS_KEYS=base64:OLD_KEY
```

A stored secret stays encrypted with the old key until somebody enters it again, so keep the old key in the list.

!!! warning

    Without the key that encrypted them, stored secrets can't be read. If you lose it, enter the secrets of every connection, language model, channel, and git remote again.

## Host

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_HOST` | `localhost` | The public hostname. The proxy gets a TLS certificate for it. |
| `DATENSTRECKE_TRUSTED_PROXIES` | `127.0.0.1/32` | The address ranges of proxies in front of the stack. The proxy trusts the client address and the scheme that they forward. |

## Storage

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_STORE` | A Docker volume | Where snapshots are kept: a folder, or an address such as `s3://bucket/prefix`, `gs://bucket/prefix`, or `az://container/prefix`. See [Keep the snapshots in a bucket](docker-compose.md#keep-the-snapshots-in-a-bucket). |

## Sign-in

| Variable | Default | Description |
| --- | --- | --- |
| `OIDC_SERVER_URL` | | The address of the identity provider. An empty value turns single sign-on off. |
| `OIDC_CLIENT_ID` | | The client ID of the application that you registered with the identity provider. |
| `OIDC_CLIENT_SECRET` | | The client secret of that application. |
| `OIDC_NAME` | `Single sign-on` | The name on the sign-in button. |
| `OIDC_EMAIL_VERIFIED` | `false` | Whether to trust every email address of the provider. Set it to `true` only for a provider that never sends the `email_verified` claim. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | | The keys of your application at Google. An empty client ID turns the button off. |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | | The same for GitHub. |
| `GITLAB_CLIENT_ID`, `GITLAB_CLIENT_SECRET` | | The same for gitlab.com. |
| `DATENSTRECKE_PASSWORD_SIGN_IN` | `false` | Whether people can sign in with an email address and a password. Without any provider, anyone can then sign up. |
| `DATENSTRECKE_ADMIN_EMAIL` | | The email address of the first administrator. The person with this address gets the `instance-admin` role. |
| `DATENSTRECKE_ADMIN_PASSWORD` | | The password of the first administrator. It's used only with password sign-in. Each start sets it again. |

See [Sign-in](sign-in.md) for how these values work together.

## Email

Projects can [send notifications](../operate/notifications.md) by email, through a mail server of yours.

| Variable | Default | Description |
| --- | --- | --- |
| `MAIL_MAILER` | `log` | `smtp` sends messages through the mail server in `MAIL_HOST`. `log` sends nothing and writes each message to the log. |
| `MAIL_HOST` | `localhost` | The address of the mail server. |
| `MAIL_PORT` | `587` | Its port. On port 465, the connection is encrypted from its start. On other ports, it's encrypted with STARTTLS if the mail server offers that. With a user name, a connection without encryption is refused. |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | | The account at the mail server. Leave both empty for a server that needs none. |
| `MAIL_FROM_ADDRESS` | `datenstrecke@localhost` | The sender of the messages. |

## Assistant

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_LANGUAGE_MODEL_HOSTS` | | The hosts that projects may connect a language model at, separated by commas, such as `api.openai.com,ollama`. An empty value allows every host that the server can reach, also in your network. Only the addresses where clouds hand out the credentials of a server are out of reach. |

See [Build with the assistant](../build/assistant.md).

## Logs

| Variable | Default | Description |
| --- | --- | --- |
| `LOG_LEVEL` | `info` | The least important messages that are logged: `trace`, `debug`, `info`, `warn`, or `error`. |

## Limits

The defaults of the following variables suit most installations. To change one, put it into `.env`. On Kubernetes, they go under `config` like all others.

| Variable | Service | Default | Description |
| --- | --- | --- | --- |
| `DATENSTRECKE_RUNTIME_TASKS` | `runtime` | `8` | How many previews, checks, and other questions the runtime answers at the same time. |
| `DATENSTRECKE_PATIENCE` | `web` | `120` | After how many seconds a preview, a check, or another question is stopped. The API ends every request after 3 minutes. |
| `DATENSTRECKE_SPARE_INTERPRETERS` | `runtime`, `worker` | `1` | How many Python processes wait for the next step of a project with their imports done. Each one needs memory. |
| `DATENSTRECKE_ASSISTANT_ANSWERS` | `web` | `32` | How many answers of the assistant each web server writes at the same time. One person gets up to 3 of them. Whoever asks for one more is told to try again. |
| `SESSION_LIFETIME` | `web` | `20160` | After how many minutes without a visit a session ends. The default is two weeks. |
| `LOG_FORMAT` | All | `text` | `json` writes each message as a JSON object on a line of its own. |
| `OIDC_GROUP_CLAIM` | `web` | `groups` | The claim of the identity provider that holds the groups of a person. |

## Development

These variables matter for the development stack that `just dev` starts:

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_PORT` | `8080` | The local port of the Studio when you start the stack with `PORTLESS=0`. |
| `COMPOSE_PROJECT_NAME` | The name of the folder | The name of the Compose project. `just install` writes it to `.env`, so that several checkouts can run side by side. |
| `APP_DEBUG` | `false` | Shows the cause of an error in the browser. The `.env` file for development turns it on. Never set it in production. |

## Related pages

- See [Deploy with Docker Compose](docker-compose.md) or [Deploy on Kubernetes](kubernetes.md) for the steps of an installation.
- See [Sign-in](sign-in.md) to connect an identity provider, or Google, GitHub, and GitLab.
