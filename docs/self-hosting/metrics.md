---
title: "Monitor an installation"
description: "Let Prometheus read how many runs there are, what waits for a worker, and how the API answers."
---

The API has numbers about the installation for [Prometheus](https://prometheus.io) and for tools that read the same format.
With them, you hear about a pool without workers or about failed runs before somebody asks.

## Where the numbers are

The API answers at `/metrics` on its own port, inside the network of the stack: `http://api:8000/metrics` with Docker Compose.
There is no sign-in, because Prometheus is a part of the same network. The numbers name projects, pools, and operations, and hold no data.

From outside, the address doesn't exist. The proxy answers with the status code 404, and the API refuses each request that a proxy passes on.

### With Docker Compose

1. In the folder of the installation, write the configuration of Prometheus:

    ```yaml title="prometheus.yml"
    scrape_configs:
      - job_name: datenstrecke
        scrape_interval: 30s
        static_configs:
          - targets: [api:8000]
    ```

1. Add Prometheus in a file that an update leaves alone:

    ```yaml title="docker-compose.override.yml"
    services:
      prometheus:
        image: prom/prometheus:latest
        volumes:
          - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
          - prometheus:/prometheus
        ports:
          - "127.0.0.1:9090:9090"

    volumes:
      prometheus:
    ```

    The port is open on the server only, because Prometheus has no sign-in either.

1. Apply the change:

    ```bash
    docker compose up -d
    ```

### On Kubernetes

The network policy of the chart lets only the pods of the installation reach the API. Name the pods of Prometheus, too:

```yaml title="values.yaml"
networkPolicy:
  metricsFrom:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: monitoring
```

Then let Prometheus read `/metrics` from the port `http` of the service `datenstrecke-api`. The name starts with the name of the release.

## The numbers

| Name | Labels | Meaning |
| --- | --- | --- |
| `datenstrecke_runs` | `project`, `environment`, `status` | How many runs there are in each state: `queued`, `running`, `succeeded`, `failed`, and `cancelled`. |
| `datenstrecke_run_duration_seconds_sum`, `datenstrecke_run_duration_seconds_count` | The same | The seconds that all finished runs have taken, and how many those are. |
| `datenstrecke_pool_waiting_tasks` | `pool` | Tasks that wait for a free worker. Temporal counts them roughly. |
| `datenstrecke_pool_running_steps` | `pool` | Steps that run now. |
| `datenstrecke_pool_workers` | `pool` | Workers that Temporal has seen in the last minutes. |
| `datenstrecke_workflow_service_up` | | `1` if Temporal answers. If it's `0`, the numbers of the pools are missing. |
| `datenstrecke_http_requests_total` | `operation`, `status` | The requests that the API has answered since it started. The operation has the name from the [schema](../reference/http-api.md#schema), such as `run_create`. |
| `datenstrecke_http_request_duration_seconds` | `operation` | How long the answers took, as a histogram. |

The `environment` is `prod`, or `dev` for all branches together.
The numbers of runs and pools are the same for every replica of the API. Each replica counts its own requests, so add those up.

## Rules to start with

```yaml title="alerts.yml"
groups:
  - name: datenstrecke
    rules:
      - alert: WorkWithoutWorker
        expr: datenstrecke_pool_waiting_tasks > 0 and datenstrecke_pool_workers == 0
        for: 5m
      - alert: ProductionRunFailed
        expr: delta(datenstrecke_runs{environment="prod", status="failed"}[15m]) > 0
      - alert: WorkflowServiceDown
        expr: datenstrecke_workflow_service_up == 0
        for: 5m
      - alert: ServerErrors
        expr: sum(rate(datenstrecke_http_requests_total{status=~"5.."}[5m])) > 0.1
        for: 10m
```

To use the file, mount it into the container and name it under `rule_files` in `prometheus.yml`.

To tell the people of a project about a failed run, use its [notifications](../operate/notifications.md) instead.

## Related pages

- See [Pools](pools.md) to add workers to a pool in which work waits.
- See [Architecture](architecture.md) for what the services do.
