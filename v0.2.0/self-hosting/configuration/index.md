An installation is configured through the `.env` file next to `docker-compose.yml`. Docker Compose reads the file and passes each value to the services that need it. After you change a value, run `docker compose up -d` to apply it.

## Required

The stack doesn't start without these three values. The `docker/env.sh` script fills them with random ones.

| Variable | Description |
| --- | --- |
| `DJANGO_SECRET_KEY` | Signs sessions. The encryption of stored secrets is derived from it as well. |
| `POSTGRES_PASSWORD` | The password of the PostgreSQL superuser, which the services use. |
| `DATENSTRECKE_ENCRYPTION_KEYS` | Encrypts the secrets of connections, channels, and git remotes, together with `DJANGO_SECRET_KEY`. A comma-separated list: the first key encrypts, and all keys decrypt. |

To rotate the encryption key, put a new key first and keep the old ones after it:

.env

```bash
DATENSTRECKE_ENCRYPTION_KEYS=new-key,old-key
```

> [!WARNING]
>
> Stored secrets can be read only with both `DJANGO_SECRET_KEY` and a key from `DATENSTRECKE_ENCRYPTION_KEYS`. If you change `DJANGO_SECRET_KEY` or lose either value, enter the secrets of every connection, channel, and git remote again.

## Version

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_VERSION` | `latest` | The [release](<https://github.com/AnH0ang/datenstrecke/releases>) to run, such as `v0.1.0`. `latest` is the newest one. |

## Host

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_HOST` | `localhost` | The public hostname. The proxy gets a TLS certificate for it. |
| `DATENSTRECKE_TRUSTED_PROXIES` | `127.0.0.1/32` | The address ranges of proxies in front of the stack. The proxy trusts the client address and the scheme that they forward. |

## Storage

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_STORE` | A Docker volume | Where snapshots are kept, as an fsspec URL such as `s3://bucket/prefix`. |

## Sign-in

| Variable | Default | Description |
| --- | --- | --- |
| `OIDC_SERVER_URL` |  | The address of the identity provider. An empty value turns single sign-on off. |
| `OIDC_CLIENT_ID` |  | The client ID of the application that you registered with the identity provider. |
| `OIDC_CLIENT_SECRET` |  | The client secret of that application. |
| `OIDC_NAME` | `Single sign-on` | The name on the sign-in button. |
| `OIDC_EMAIL_VERIFIED` | `false` | Whether to trust every email address of the provider. Set it to `true` only for a provider that never sends the `email_verified` claim. |
| `DATENSTRECKE_PASSWORD_SIGN_IN` | `false` | Whether people can sign in with an email address and a password. Without an identity provider, anyone can then sign up. |
| `DATENSTRECKE_ADMIN_EMAIL` |  | The email address of the first administrator. The person with this address gets the `instance-admin` role. |
| `DATENSTRECKE_ADMIN_PASSWORD` |  | The password of the first administrator. It's used only with password sign-in. |

See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/sign-in/index.md>) for how these values work together.

## Development

These variables matter for the development stack that `just dev` starts:

| Variable | Default | Description |
| --- | --- | --- |
| `DATENSTRECKE_PORT` | `8080` | The local port of the Studio when you start the stack with `PORTLESS=0`. |
| `COMPOSE_PROJECT_NAME` | `datenstrecke` | The name of the Compose project. Set it to run two stacks side by side. |
| `DJANGO_DEBUG` | `false` | Turns on the debug mode of the API. The development stack sets it. Never set it in production. |

## Related pages

- See [Deploy with Docker Compose](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/docker-compose/index.md>) for the steps of an installation.
- See [Sign-in](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/sign-in/index.md>) to connect an identity provider.
