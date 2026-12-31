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
| `DJANGO_SECRET_KEY` | Signs sessions, and encrypts the secrets of connections, language models, channels, git remotes, and second factors. |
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

:::warning

Stored secrets can be read only with the same `DJANGO_SECRET_KEY` and a key from `DATENSTRECKE_ENCRYPTION_KEYS` that encrypted them. If you change `DJANGO_SECRET_KEY` or lose either value, enter the secrets of every connection, language model, channel, and git remote again. People with a second factor can't sign in with a password then, until you [take it away](access.md#second-factors).

:::

## Host

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_HOST` | `localhost` | The public hostname. The proxy gets a TLS certificate for it. |
| `DATENSTRECKE_STUDIO_URL` | `https://` and `DATENSTRECKE_HOST` | The address that links in emails and notifications start with. Set it if people reach the Studio at another one, such as `https://data.example.com:8443`. |
| `DATENSTRECKE_TRUSTED_PROXIES` | `127.0.0.1/32` | The address ranges of your own proxies in front of the stack, separated by spaces. The proxy of the stack trusts the client address and the scheme that they forward. Name no range that people come from, because the limit on tries to sign in counts for each client address. |
| `DATENSTRECKE_PROXY_HOPS` | `2` | How many proxies a request passes at most, with the one of the stack. The limits on tries count the client in front of them. The default fits an installation without a proxy of your own and one with a single proxy in front. Set it to `3` if there are two in a row, such as a content delivery network and a load balancer. With a number that's too high, a client can make its address up. |

## Version

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_IMAGE_TAG` | The release of the Compose file | The tag of the image that the API and the workers run. Leave it out, so that each Compose file starts the image that it belongs to. To try a commit of `main` before its release, take `docker-compose.yml` from that commit and set `sha-` with the full ID of the commit. |

## Storage

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_STORE` | A Docker volume | Where snapshots are kept, as an fsspec URL such as `s3://bucket/prefix`. |

## Code of projects

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_SANDBOX` | `auto` | Whether the code of projects runs in a [jail](several-customers.md#run-project-code-in-a-jail): `on`, `off`, or `auto` for wherever the machine allows it. |
| `DATENSTRECKE_ALLOW_PRIVATE_NETWORKS` | `true` | Whether projects may reach private addresses. See [Close private networks](several-customers.md#close-private-networks). |
| `DATENSTRECKE_REACHABLE_NETWORKS` | None | Networks that projects may reach although a rule would forbid it, separated by commas. |
| `DATENSTRECKE_NOTEBOOK_HOST` | None | A [domain only for notebooks](several-customers.md#a-domain-for-notebooks). |
| `DATENSTRECKE_WORKER_THREADS` | `4` | How many steps or previews a worker runs at once. |
| `DATENSTRECKE_NOTEBOOK_SESSIONS` | `20` | How many notebook sessions a worker of the `interactive` pool serves at once. |

## Organizations

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_SIGN_UP_ORGANIZATIONS` | `false` | Whether everybody who signs up gets an [organization](../manage/organizations.md) of their own. Otherwise, they come into the first one. |
| `DATENSTRECKE_LIMITS` | None | How much an organization may use, such as `steps=2,memory_gb=4`. See [Limits](several-customers.md#limits). |

## Backup

See [Back up and restore](backup.md).

| Variable | Default | Description |
| --- | --- | --- |
| `BACKUP_REPOSITORY` | The folder in `BACKUP_FOLDER` | Where restic keeps the backups, such as `s3:https://s3.example.com/acme-backup`. |
| `BACKUP_FOLDER` | `./backup` | A folder of the server for the backups. |
| `BACKUP_PASSWORD` | None | Encrypts the backups. Without it, nobody can read them. |
| `BACKUP_KEY_ID`, `BACKUP_KEY_SECRET` | None | The access key for a bucket. |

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
| `DATENSTRECKE_PASSWORD_SIGN_IN` | `false` | Whether people can sign in with an email address and a password. To let them sign up or choose a new password by themselves, also set up [email](#email). |
| `DATENSTRECKE_SIGN_UP` | `true` | Whether somebody whom nobody added can make an account: on the sign-up form, or by signing in with Google, GitHub, or GitLab. Set it to `false` on a server that other people can reach. |
| `DATENSTRECKE_SIGN_UP_PROJECTS` | `true` | Whether an account that somebody made that way can create projects. Their code runs on the workers. See [Decide who can create projects](sign-in.md#decide-who-can-create-projects). |
| `DATENSTRECKE_ADMIN_EMAIL` | | The email address of the first administrator. The person with this address gets the `instance-admin` role. |
| `DATENSTRECKE_ADMIN_PASSWORD` | | The password of the first administrator, until they choose another one in the Studio. It's used only with password sign-in. |

See [Sign-in](sign-in.md) for how these values work together.

## Email

[Notifications](../operate/notifications.md) and [reports](../operate/reports.mdx#send-a-report-by-email) by email, [links to sign up](sign-in.md#use-password-sign-in), [invitations](../manage/members.md#invite-somebody-without-an-account), and [links for a new password](../manage/account.md#choose-a-new-password-if-you-forgot-yours) need a way to send mail. That's either the API of a provider, such as Resend, or a mail server. The API and the workers connect to it.

### Through the API of a provider

| Variable | Default | Description |
| --- | --- | --- |
| `MAIL_PROVIDER` | | The provider, such as `resend`. An empty value uses the [mail server](#through-a-mail-server) instead. |
| `MAIL_OPTIONS` | | The settings of the provider, such as `api_key=re_...`. Separate several with a comma and without a space. |
| `MAIL_FROM` | `datenstrecke@` and `DATENSTRECKE_HOST` | The address that messages come from, also through a mail server. Providers accept only a domain that you verified with them. |

For Resend, do the following:

1. In Resend, [add your domain](https://resend.com/domains) and verify it. Leave the tracking of clicks off, as it is by default. It would replace the links in the messages.
1. [Create an API key](https://resend.com/api-keys) with the permission **Sending access**.
1. Set these values:

    ```bash title=".env"
    MAIL_PROVIDER=resend
    MAIL_OPTIONS=api_key=re_...
    MAIL_FROM=datenstrecke@example.com
    ```

1. Apply the change, and send a message to yourself:

    ```bash
    docker compose up -d
    docker compose exec api python manage.py sendtestemail you@example.com
    ```

datenstrecke sends through [Anymail](https://anymail.dev/en/stable/esps/), so other providers work in the same way:

| Provider | `MAIL_PROVIDER` | `MAIL_OPTIONS` |
| --- | --- | --- |
| Brevo | `brevo` | `api_key=...` |
| MailerSend | `mailersend` | `api_token=...` |
| Mailgun | `mailgun` | `api_key=...,sender_domain=mg.example.com`, and for the EU also `api_url=https://api.eu.mailgun.net/v3` |
| Mailjet | `mailjet` | `api_key=...,secret_key=...` |
| Mailtrap | `mailtrap` | `api_token=...` |
| Postmark | `postmark` | `server_token=...` |
| Resend | `resend` | `api_key=...` |
| Scaleway | `scaleway` | `secret_key=...,project_id=...` |
| SendGrid | `sendgrid` | `api_key=...` |
| SparkPost | `sparkpost` | `api_key=...` |

The options of a provider are its settings in Anymail, in small letters and without the name of the provider: `RESEND_API_KEY` there is `api_key` here. If a name is wrong or a key is missing, the `migrate` service stops with a message that says so. For a provider that isn't in the list, such as Amazon SES, use its mail server.

### Through a mail server

| Variable | Default | Description |
| --- | --- | --- |
| `SMTP_HOST` | | The address of the mail server. If this and `MAIL_PROVIDER` are empty, no mail goes out. |
| `SMTP_PORT` | `587` | The port of the mail server. |
| `SMTP_SECURITY` | `starttls` | How the connection is encrypted: `starttls`, `tls` for a server that expects encryption from the start, usually on port 465, or `none`. |
| `SMTP_USER` | | The user name. Leave it empty for a server without a sign-in. |
| `SMTP_PASSWORD` | | The password of that user. |
| `SMTP_FROM` | | The address that messages come from, if `MAIL_FROM` is empty. Many servers accept only addresses of their own domain. |

To check the values, add a channel of the kind **E-mail** to a project and click **Test**.

## Assistant

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_LANGUAGE_MODEL_HOSTS` | | The hosts that projects may connect a language model at, separated by commas, such as `api.openai.com,ollama`. An empty value allows every host that the API can reach, also in your network. |
| `ASSISTANT_PROVIDER` | | The provider of the [models for every project](#provide-models-to-every-project), such as `anthropic`. With an empty value, there are none. |
| `ASSISTANT_OPTIONS` | | The settings of the provider, such as `api_key=sk-ant-...`. Separate several with a comma and without a space. |
| `ASSISTANT_MODELS` | For `anthropic`: `claude-opus-5-6,claude-sonnet-5-6,claude-haiku-5-5` | The models to choose from, separated by commas. Every other provider needs this list. |
| `ASSISTANT_SEES_ROWS` | `false` | Whether [rows and values](../build/assistant.mdx#what-the-model-sees) of every project may be sent to these models. |
| `DATENSTRECKE_ASSISTANT_ANSWERS` | `6` | How many answers each of the two processes of the API writes at the same time. Each one holds 1 of 16 threads while the model writes. Whoever asks for one more is told to try again. |

### Provide models to every project

Without a provider, each project [connects a model of its own](../build/assistant.mdx#connect-a-model). To give all projects the same models, set these values, here for Claude:

```bash title=".env"
ASSISTANT_PROVIDER=anthropic
ASSISTANT_OPTIONS=api_key=sk-ant-...
```

Then apply the change with `docker compose up -d`, and test one of the models under **Settings** > **Assistant** of a project. If a name is wrong or a key is missing, the test says so.

People choose one of the models below the message field. A chat starts with the first one in the list, so put a cheaper model first to save money.

datenstrecke uses [Pydantic AI](https://pydantic.dev/docs/ai/models/overview/), so other providers work in the same way:

| Provider | `ASSISTANT_PROVIDER` | `ASSISTANT_OPTIONS` |
| --- | --- | --- |
| Anthropic | `anthropic` | `api_key=...` |
| Azure | `azure` | `api_key=...,azure_endpoint=https://example.openai.azure.com,api_version=...` |
| DeepSeek | `deepseek` | `api_key=...` |
| Ollama | `ollama` | `base_url=http://ollama:11434/v1` |
| OpenAI | `openai` | `api_key=...` |
| OpenRouter | `openrouter` | `api_key=...` |
| Any server with the Chat Completions API of OpenAI, such as vLLM | `openai` | `base_url=https://models.example.com/v1`, and `api_key=...` if it wants one |

There is one provider at a time. OpenRouter has the models of many with one key. Providers with a library of their own, such as Mistral, Google, and Amazon Bedrock, aren't part of the image.

Everybody with the `assistant:use` scope in any project spends your money, and somebody who [creates a project](sign-in.md#decide-who-can-create-projects) has it there. So take a key only for this installation, and set a spend limit for it at the provider.

Nobody can read the key in the Studio. With Docker Compose, only the API gets it, and not the workers, where the code of projects runs. On Kubernetes, the workers get every key of the Secret.

If you set `DATENSTRECKE_LANGUAGE_MODEL_HOSTS`, name the host of the provider there too.

See [Build with the assistant](../build/assistant.mdx).

## Monitoring

| Variable | Default | Description |
| --- | --- | --- |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | The address of an OpenTelemetry collector, such as `http://collector:4318`. Without it, there are no traces. |

See [Traces of runs](metrics.md#traces-of-runs) for what they hold and for the other variables of OpenTelemetry.

| Variable | Default | Description |
| --- | --- | --- |
| `SENTRY_DSN` | | The DSN of a project in Sentry for the errors of the API and the workers. Without it, they stay in the log. |
| `SENTRY_STUDIO_DSN` | | The DSN of a project in Sentry for the errors of the Studio in the browsers of people. Everybody who can open the sign-in page can read it. |
| `SENTRY_ENVIRONMENT` | `production` | The name of this installation in Sentry, such as `staging`. |
| `SENTRY_RELEASE` | `datenstrecke@VERSION` | The release that Sentry shows. Set it when you run an image that isn't a release. |

See [Errors in Sentry](metrics.md#errors-in-sentry) for how to set it up and for what is sent.

## What is sent to others

The makers of datenstrecke collect no usage data.

You can collect some about your own installation, in a project of PostHog that belongs to you. It's off by default, and each person is asked first. See [Usage data](usage-data.md).

Errors go to [a project of yours in Sentry](metrics.md#errors-in-sentry), if you name one.

Once a day, a worker asks GitHub for the newest release, so that the **System** page can tell the administrators of the instance about it.

The request goes to `api.github.com`. It says nothing about your installation, not even its version. GitHub sees what it sees of any request: the address of your server, and the name `datenstrecke` as the program that asks. Without a connection to the internet, there's no notice and no error.

MLflow sends anonymous data on how it's used to its developers by default. datenstrecke turns that off for the MLflow server, for the API and the workers, and for the models that it trains on the command line. The [documentation of MLflow](https://mlflow.org/docs/latest/community/usage-tracking/) lists what the data holds.

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_RELEASE_CHECK` | `true` | Whether to ask GitHub for the newest release. Set it to `false` to ask nobody. |
| `DATENSTRECKE_POSTHOG_TOKEN` | | The token of a project of PostHog, to follow how people use your installation. Without it, nobody is asked and nothing is sent. |
| `DATENSTRECKE_POSTHOG_HOST` | `https://eu.i.posthog.com` | Where that project is. |
| `MLFLOW_DISABLE_TELEMETRY` | `true` | Whether MLflow keeps its usage data to itself. Set it to `false` to send the data. On the command line, set it in your shell. |

## Imprint and privacy policy

If people outside of your company can open the Studio, you usually have to tell them who runs it and what happens with their data. Write both pages yourself, because they're about your installation, and set where they are. The sign-in pages and the **Help** menu then link to them.

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_IMPRINT_URL` | | The address of your imprint, such as `https://example.com/imprint`. Without it, there's no link. |
| `DATENSTRECKE_PRIVACY_URL` | | The address of your privacy policy. Without it, there's no link. |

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
