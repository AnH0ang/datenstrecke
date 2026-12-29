---
title: "Deploy on Kubernetes"
description: "Run datenstrecke on a Kubernetes cluster with the Helm chart."
---

The Helm chart runs the same services as [Docker Compose](docker-compose.md) on a cluster: the Studio, the API, a worker, PostgreSQL, Redis, MLflow, and a proxy in front of them.
TLS ends at the ingress or the gateway of your cluster.

!!! warning

    The workers and the runtime run the Python code of projects. Whoever can write code in a project can do what these pods can do. They get no token for the Kubernetes API, but they can reach what your network lets them reach.

## Before you begin

Make sure that you have the following:

- A cluster with Kubernetes 1.27 or newer and a default storage class
- [Helm](https://helm.sh/docs/intro/install/) 3 and `kubectl` with access to the cluster
- An ingress controller or a gateway, and a hostname that points to it, such as `datenstrecke.example.com`
- Optional: An identity provider that speaks OpenID Connect

## Create the secrets

The chart reads every secret value from a Kubernetes Secret that you create. It never generates one, so an update can't replace a key.

1. Create a namespace:

    ```bash
    kubectl create namespace datenstrecke
    ```

1. Create the Secret with random values:

    ```bash
    kubectl create secret generic datenstrecke --namespace datenstrecke \
      --from-literal=APP_KEY="base64:$(openssl rand -base64 32)" \
      --from-literal=DATENSTRECKE_ADMIN_PASSWORD="$(openssl rand -hex 24)" \
      --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 24)"
    ```

    Every key of the Secret becomes an environment variable of the server, in all of its pods. Add other secret values, such as `OIDC_CLIENT_SECRET`, in the same way.

!!! warning

    `APP_KEY` encrypts sessions, and the secrets of connections, language models, channels, and git remotes. Without it, the secrets can't be read. Back the Secret up apart from the database.

## Install the chart

1. Clone the repository at the [release](https://github.com/AnH0ang/datenstrecke/releases) that you want to run, and go to its folder:

    ```bash
    git clone --branch vX.Y.Z https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
    ```

    The chart runs the image of the same release.

1. Write a file with your values. Everything under `config` is an environment variable from [Configuration](configuration.md):

    ```yaml title="values.yaml"
    host: datenstrecke.example.com

    config:
      DATENSTRECKE_ADMIN_EMAIL: you@example.com
      DATENSTRECKE_PASSWORD_SIGN_IN: "true"

    ingress:
      enabled: true
      className: traefik
      annotations:
        cert-manager.io/cluster-issuer: letsencrypt
      tlsSecret: datenstrecke-tls
    ```

    For an identity provider, set the `OIDC_` variables and turn password sign-in off. See [Sign-in](sign-in.md).

    For a cluster with the Gateway API, set `httpRoute` instead of `ingress`:

    ```yaml title="values.yaml"
    httpRoute:
      enabled: true
      parentRefs:
        - name: public
          namespace: gateways
    ```

1. Install the chart:

    ```bash
    helm install datenstrecke ./helm --namespace datenstrecke --values values.yaml
    ```

1. Wait until the web server is ready:

    ```bash
    kubectl --namespace datenstrecke rollout status deployment/datenstrecke-web --timeout=10m
    ```

1. Check that the proxy, the web server, and the database work together:

    ```bash
    helm test datenstrecke --namespace datenstrecke
    ```

1. Read the password of the first administrator:

    ```bash
    kubectl --namespace datenstrecke get secret datenstrecke \
      --output jsonpath='{.data.DATENSTRECKE_ADMIN_PASSWORD}' | base64 --decode
    ```

1. Open `https://datenstrecke.example.com` in a browser and sign in.

The chart starts the following pods:

| Pods | What they do | Values |
| --- | --- | --- |
| `datenstrecke-proxy` | Take every request, and ask the web server before one to MLflow or to a notebook. | `proxy` |
| `datenstrecke-web` | Answer the API and serve the Studio. | `web` |
| `datenstrecke-runtime` | Runs previews, checks, queries, flow tests, and notebook sessions. Always one pod. | `runtime`, `cache` |
| `datenstrecke-worker-…` | Run the steps of builds. One group for each pool. | `workers`, `cache` |
| `datenstrecke-scheduler` | Starts the builds of triggers, and the deletion of old snapshots. Always one pod. | `scheduler` |
| `datenstrecke-migrate-…` | A job that migrates the database. The pods of the server wait for it. | |
| `datenstrecke-postgres` | PostgreSQL | `database`, `postgres` |
| `datenstrecke-redis` | Redis, the queue of the workers | `redis` |
| `datenstrecke-mlflow` | MLflow | `mlflow` |

The comments in [`values.yaml`](https://github.com/AnH0ang/datenstrecke/blob/main/helm/values.yaml) of the chart describe every value.

### Settings of the ingress

The ingress or the gateway must let the following through:

- Requests that take up to 5 minutes without an answer, such as publishing a branch or creating a project from a git repository
- WebSockets, for notebook sessions
- Uploads as large as your data files

The proxy believes the scheme and the client address that the ingress forwards, if the ingress has a private address. If its pods have other addresses, such as `100.64.0.0/10`, name them in `proxy.trustedProxies`. Otherwise signing in fails.
The web server believes the proxy by the same rule. If the pods of your cluster have no private addresses, also list their ranges in `TRUSTED_PROXIES` under `config`, separated by commas.

### Try it without an ingress

To look at datenstrecke before you set up a hostname, leave `host` and `ingress` out of your values. After the installation, forward a port:

```bash
kubectl --namespace datenstrecke port-forward service/datenstrecke 8080:80
```

Then open `http://localhost:8080` in Chrome or Firefox. Safari doesn't keep the session, because its cookie needs HTTPS.

## Storage

| Volume claim | Holds | Value |
| --- | --- | --- |
| `datenstrecke` | The git repositories, the uploaded files, and the snapshots. All pods of the server share it. | `storage` |
| `data-datenstrecke-postgres-0` | The databases of datenstrecke and MLflow. | `postgres.size` |
| `datenstrecke-mlflow` | The stored models. | `mlflow.size` |
| `data-datenstrecke-redis-0` | The steps that wait for a worker. It needs no backup. | `redis.size` |
| `cache-datenstrecke-…` | The Python environments of projects, one claim for the runtime and one for each worker. It needs no backup. | `cache` |

Back up the first three, and the Secret with the keys.

### Run workers on several nodes

Most storage classes give a volume to one node at a time. The chart therefore keeps all pods of the server on the same node.
To spread them, choose a storage class that supports `ReadWriteMany`, such as one for NFS, before you install the chart:

```yaml title="values.yaml"
storage:
  accessMode: ReadWriteMany
  storageClass: nfs
```

### Keep the snapshots in a bucket

To keep snapshots in object storage, set `DATENSTRECKE_STORE` to the address of the bucket before the first build:

```yaml title="values.yaml"
config:
  DATENSTRECKE_STORE: gs://acme-datenstrecke/store

serviceAccount:
  annotations:
    iam.gke.io/gcp-service-account: datenstrecke@acme.iam.gserviceaccount.com
```

The server finds its credentials in the metadata service of the cloud, such as Workload Identity on Google Cloud or the role of the node on AWS. It also reads the usual environment variables, so you can put `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` into the Secret.
For Amazon S3, also set `AWS_REGION` under `config` if the bucket isn't in `us-east-1`.

### Use a PostgreSQL server of your own

1. On the server, create the databases `datenstrecke` and `mlflow`, and a user that owns them.

1. Put the password of the user into the Secret as `POSTGRES_PASSWORD`. Use only letters and digits, because it becomes part of a URL.

1. Name the server. The chart then runs no PostgreSQL:

    ```yaml title="values.yaml"
    database:
      host: db.example.com
      user: datenstrecke
      tls: true
    ```

### Use a Redis server of your own

1. Make sure that the server keeps its data over a restart, and that its `maxmemory-policy` is `noeviction`. Otherwise it can lose steps that wait for a worker.

1. Put its address into the Secret as `REDIS_URL`, such as `rediss://user:password@redis.example.com:6379`.

1. Turn off the Redis of the chart:

    ```yaml title="values.yaml"
    redis:
      enabled: false
    ```

## Workers and pools

Each entry of `workers` is a [pool](pools.md) with its own number of workers, resources, and nodes:

```yaml title="values.yaml"
workers:
  default:
    replicas: 3
  highmem:
    replicas: 1
    concurrency: 1
    resources:
      requests:
        memory: 64Gi
    nodeSelector:
      pool: highmem
```

The pool `default` is required.
A pool on other nodes than the web server needs [shared storage](#run-workers-on-several-nodes).

A worker runs up to four steps at the same time, unless you set `concurrency`.
The chart sets no resource requests or limits. Give the workers enough memory for the biggest steps that run at the same time.

Previews, checks, and notebooks run in the `runtime` pod. It can't have replicas, so give it more resources instead:

```yaml title="values.yaml"
runtime:
  resources:
    requests:
      memory: 8Gi
```

## Network access

Redis, MLflow, and notebook sessions have no sign-in of their own. The proxy asks the web server before each request to MLflow and to a notebook, and nothing leads to Redis from outside.
A network policy keeps other pods of the cluster from going around the proxy. It has an effect only if the network plugin of your cluster enforces policies, such as Calico or Cilium.

## Update

1. Get the new release:

    ```bash
    git fetch --tags && git checkout vX.Y.Z
    ```

1. Upgrade the installation:

    ```bash
    helm upgrade datenstrecke ./helm --namespace datenstrecke --values values.yaml
    ```

A job applies the database migrations. The new pods of the server wait for it, while the old web server goes on answering.
A worker gets 40 seconds to finish the steps that it runs. A step that takes longer is stopped, and starts again on the new worker.
Notebook sessions end, and their changes are saved to the branch as if somebody had stopped them.

An installation of v0.3.0 or older can't be updated in place. See [Replace an installation of v0.3.0 or older](docker-compose.md#replace-an-installation-of-v030-or-older).

After you change the Secret, restart the pods that read it:

```bash
kubectl --namespace datenstrecke rollout restart \
  deployment/datenstrecke-web deployment/datenstrecke-scheduler \
  statefulset/datenstrecke-runtime statefulset/datenstrecke-worker-default
```

## Uninstall

```bash
helm uninstall datenstrecke --namespace datenstrecke
```

The volume claims with data and the Secret stay, and an installation with the same name uses them again.
To delete all data as well, delete the namespace.

## Related pages

- See [Configuration](configuration.md) for every environment variable.
- See [Sign-in](sign-in.md) to connect an identity provider, or Google, GitHub, and GitLab.
- See [Architecture](architecture.md) for how the services work together.
