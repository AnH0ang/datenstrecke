---
title: "Deploy on Kubernetes"
description: "Run datenstrecke on a Kubernetes cluster with the Helm chart."
---

The Helm chart runs the same services as [Docker Compose](docker-compose.md) on a cluster: the Studio, the API, two workers, PostgreSQL, Temporal, MLflow, and a proxy in front of them.
TLS ends at the ingress or the gateway of your cluster.

:::warning

A worker runs the Python code of projects. Whoever can write code in a project can do what its worker can do. The pods get no token for the Kubernetes API, but they can reach what your network lets them reach.

:::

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
      --from-literal=DATENSTRECKE_ADMIN_PASSWORD="$(openssl rand -hex 24)" \
      --from-literal=DJANGO_SECRET_KEY="$(openssl rand -hex 24)" \
      --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 24)"
    ```

    Every key of the Secret becomes an environment variable of the API and the workers. Add other secret values, such as `MAIL_OPTIONS` and `SMTP_PASSWORD`, in the same way.

    The workers run the code of projects. Put what only the API needs into a second Secret, and name it as `apiSecret` in the values: `DATENSTRECKE_ADMIN_PASSWORD`, `OIDC_CLIENT_SECRET`, `ASSISTANT_OPTIONS`, and `TURNSTILE_SECRET_KEY`.

:::warning

`DJANGO_SECRET_KEY` encrypts the secrets of connections and channels. Without it, the secrets can't be read. Back the Secret up apart from the database.

:::

## Install the chart

1. Clone the repository at the [release](https://github.com/AnH0ang/datenstrecke/releases) that you want to run, and go to its folder:

    ```bash
    git clone --branch vX.Y.Z https://github.com/AnH0ang/datenstrecke.git && cd datenstrecke
    ```

    The chart runs the images of the same release.

1. Write a file with your values. Everything under `config` is an environment variable from [Configuration](configuration.md):

    ```yaml title="values.yaml"
    host: datenstrecke.example.com

    config:
      DATENSTRECKE_ADMIN_EMAIL: you@example.com
      DATENSTRECKE_PASSWORD_SIGN_IN: "true"
      DATENSTRECKE_SIGN_UP: "false"

    ingress:
      enabled: true
      className: traefik
      annotations:
        cert-manager.io/cluster-issuer: letsencrypt
      tlsSecret: datenstrecke-tls
    ```

    With these values, nobody can sign up. Other people come in when a member [invites them](../manage/members.md#invite-somebody-without-an-account).

    For an identity provider, set the `OIDC_` variables and turn password sign-in off. See [Sign-in](sign-in.md).

    To send invitations and links for a new password, set `MAIL_PROVIDER` and `MAIL_FROM` here, and `MAIL_OPTIONS` with the key in the Secret. See [Email](configuration.md#email).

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

1. Wait until the API is ready:

    ```bash
    kubectl --namespace datenstrecke rollout status deployment/datenstrecke-api --timeout=10m
    ```

1. Check that the proxy, the API, and the database work together:

    ```bash
    helm test datenstrecke --namespace datenstrecke
    ```

1. Read the password of the first administrator:

    ```bash
    kubectl --namespace datenstrecke get secret datenstrecke \
      --output jsonpath='{.data.DATENSTRECKE_ADMIN_PASSWORD}' | base64 --decode
    ```

1. Open `https://datenstrecke.example.com` in a browser and sign in.

The comments in [`values.yaml`](https://github.com/AnH0ang/datenstrecke/blob/main/helm/values.yaml) of the chart describe every value.

### Settings of the ingress

The ingress or the gateway must let the following through:

- Requests that take up to 5 minutes without an answer, such as previews and answers of the assistant
- WebSockets, for notebook sessions
- Uploads as large as your data files

The proxy believes the scheme and the client address that the ingress forwards, if the ingress has a private address. If its pods have other addresses, such as `100.64.0.0/10`, name them in `proxy.trustedProxies`. Otherwise signing in fails.

If people reach the ingress from private addresses, such as over a VPN, set `proxy.trustedProxies` to the range of the ingress pods alone. The limit on tries to sign in counts for each client address, and somebody whose own address is in a trusted range can make another one up.

If there's another proxy in front of the ingress, such as a content delivery network, set `DATENSTRECKE_PROXY_HOPS` to `"3"` in `config`. Otherwise everybody who comes through the same server of it shares one limit. See [Configuration](configuration.md#host).

### Try it without an ingress

To look at datenstrecke before you set up a hostname, leave `host` and `ingress` out of your values. After the installation, forward a port:

```bash
kubectl --namespace datenstrecke port-forward service/datenstrecke 8080:80
```

Then open `http://localhost:8080` in Chrome or Firefox. Safari doesn't keep the session, because its cookie needs HTTPS.

## Storage

| Volume claim | Holds | Value |
| --- | --- | --- |
| `datenstrecke` | The git repositories, the uploaded files, and the snapshots. The API and all workers share it. | `storage` |
| `data-datenstrecke-postgres-0` | The databases of datenstrecke, Temporal, and MLflow. | `postgres.size` |
| `datenstrecke-mlflow` | The stored models. | `mlflow.size` |
| `cache-datenstrecke-worker-…` | The Python environments of projects, one claim for each worker. It needs no backup. | `cache` |

Back up the first three, and the Secret with the keys.

### Run workers on several nodes

Most storage classes give a volume to one node at a time. The chart therefore keeps the API and all workers on the same node.
To spread them, choose a storage class that supports `ReadWriteMany`, such as one for NFS, before you install the chart:

```yaml title="values.yaml"
storage:
  accessMode: ReadWriteMany
  storageClass: nfs
```

### Keep the snapshots in a bucket

To keep snapshots in object storage, set `DATENSTRECKE_STORE` to an fsspec URL before the first build:

```yaml title="values.yaml"
config:
  DATENSTRECKE_STORE: gs://acme-datenstrecke/store

serviceAccount:
  annotations:
    iam.gke.io/gcp-service-account: datenstrecke@acme.iam.gserviceaccount.com
```

The credentials must come from the metadata service of the cloud, such as Workload Identity on Google Cloud or the role of the node on AWS.
Credentials in environment variables don't work, and neither do IAM roles for service accounts on Amazon EKS, because a step doesn't see the variables of its worker.

### Use a PostgreSQL server of your own

1. On the server, create the databases `datenstrecke`, `temporal`, `temporal_visibility`, and `mlflow`, and a user that owns them.

1. Put the password of the user into the Secret as `POSTGRES_PASSWORD`.

1. Name the server. The chart then runs no PostgreSQL:

    ```yaml title="values.yaml"
    database:
      host: db.example.com
      user: datenstrecke
      tls: true
    ```

## Workers and pools

Each entry of `workers` is a [pool](pools.md) with its own number of workers, resources, and nodes:

```yaml title="values.yaml"
workers:
  default:
    replicas: 3
  highmem:
    replicas: 1
    resources:
      requests:
        memory: 64Gi
    nodeSelector:
      pool: highmem
```

A pool on other nodes than the API needs [shared storage](#run-workers-on-several-nodes).

The chart sets no resource requests or limits. Set the memory of the workers to what your biggest step needs, because a worker runs up to four steps at the same time.

## Network access

MLflow, Temporal, and notebook sessions have no sign-in of their own. The proxy asks the API before each request to them.
A network policy keeps other pods of the cluster from going around the proxy. It has an effect only if the network plugin of your cluster enforces policies, such as Calico or Cilium.

To let Prometheus read the numbers of the API, name its pods in `networkPolicy.metricsFrom`. See [Monitor an installation](metrics.md#on-kubernetes).

## Run project code in a jail

With `sandbox.enabled`, the workers put the code of projects into a [jail](several-customers.md#run-project-code-in-a-jail):

```yaml title="values.yaml"
sandbox:
  enabled: true
```

It needs Kubernetes 1.33 or newer, nodes that support [user namespaces](https://kubernetes.io/docs/concepts/workloads/pods/user-namespaces/), and a namespace whose [security standard](https://kubernetes.io/docs/concepts/security/pod-security-standards/) is `privileged`, because the workers get the seccomp profile `Unconfined`. They still run without root and without capabilities. A worker that can't make a jail doesn't start, and says why in its log.

Private networks are closed to projects then. Open what they need with `DATENSTRECKE_REACHABLE_NETWORKS` in `config`.

For notebooks at a [domain of their own](several-customers.md#a-domain-for-notebooks), set `notebookHost`. The ingress or gateway needs a certificate for all names below it.

## Update

Update one release after another. Temporal supports an upgrade only from one minor version to the next, and a release can bring a new one.

1. Get the new release:

    ```bash
    git fetch --tags && git checkout vX.Y.Z
    ```

1. Upgrade the installation:

    ```bash
    helm upgrade datenstrecke ./helm --namespace datenstrecke --values values.yaml
    ```

A job applies the database migrations. The new API and workers wait for it, while the old API goes on answering.

:::warning

Ask everybody to stop their notebook sessions before an update. The changes in a notebook are saved when its session stops, and an update ends the sessions without saving them.

:::

After you change the Secret, restart the pods that read it:

```bash
kubectl --namespace datenstrecke rollout restart deployment/datenstrecke-api \
  statefulset/datenstrecke-worker-default statefulset/datenstrecke-worker-interactive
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
