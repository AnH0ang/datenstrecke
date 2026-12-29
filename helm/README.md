# datenstrecke

Runs [datenstrecke](https://github.com/AnH0ang/datenstrecke) on Kubernetes.

The chart needs a Secret that you create first. It never generates one, so an update can't replace a key:

```bash
kubectl create secret generic datenstrecke --namespace datenstrecke \
  --from-literal=APP_KEY="base64:$(openssl rand -base64 32)" \
  --from-literal=DATENSTRECKE_ADMIN_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 24)"
```

Keep a copy of the Secret apart from the database. Without `APP_KEY`, nobody can read the secrets of connections again.

```bash
helm install datenstrecke ./helm --namespace datenstrecke --values values.yaml
```

[Deploy on Kubernetes](../docs/self-hosting/kubernetes.md) has every step, and the comments in [`values.yaml`](values.yaml) describe every value.

## What runs

| Pods | Do | Values |
| --- | --- | --- |
| `proxy` | Take every request, and ask `web` before one to MLflow or to a notebook. | `proxy` |
| `web` | Answer the API and serve the Studio. | `web` |
| `runtime` | Previews, checks and notebook sessions. Always one pod. | `runtime`, `cache` |
| `worker-…` | The steps of builds. One group for each pool. | `workers`, `cache` |
| `scheduler` | Fires triggers and deletes old snapshots. Always one pod. | `scheduler` |
| `migrate-…` | A job that migrates the database. The four above wait for it. | |
| `postgres` | All state. Not there with a server of your own. | `database`, `postgres` |
| `redis` | The queue and the cache. Not there with a server of your own. | `redis` |
| `mlflow` | Experiments and models. | `mlflow` |

## Upgrade from 0.3.0

The server is a new program, and it no longer needs Temporal. It cannot read the database of 0.3.0: the Studio starts without projects, users and connections. Connect each project to a git host before the upgrade, and create it from there afterwards. Before the upgrade, add `APP_KEY` to the Secret. New pods don't start without it:

```bash
kubectl patch secret datenstrecke --namespace datenstrecke \
  --patch "{\"stringData\": {\"APP_KEY\": \"base64:$(openssl rand -base64 32)\"}}"
```

Then change your values. Helm refuses the old names:

| Old | New |
| --- | --- |
| `api` | `web` |
| `workers.interactive` | `runtime`, without `replicas` |
| `temporal`, `temporalUi` | Gone |

- `DJANGO_SECRET_KEY` and the variables `DJANGO_…`, `TEMPORAL_…` and `DATENSTRECKE_ENCRYPTION_KEYS` have no effect any more.
- `POSTGRES_PASSWORD` may have only letters and digits, because it becomes part of an address.
- Nobody uses the databases `temporal` and `temporal_visibility` any more. You can delete them.
- The deployment `…-api` is now `…-web`. The Studio is offline from the start of this upgrade until the migration is done.
