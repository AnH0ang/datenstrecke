---
title: "Monitor an installation"
description: "Let Prometheus read how many runs there are, what waits for a worker, and how the API answers. Send a trace of each run to OpenTelemetry, and errors to Sentry."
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

## Traces of runs

A trace shows where the time of a run went: from the request that started it, over the plan, to each step.
The API and the workers send one trace for each run to a collector of [OpenTelemetry](https://opentelemetry.io), such as Jaeger, Grafana Tempo, or the service of a cloud.

Traces are off until you name a collector. Until then, no code of OpenTelemetry is loaded.

### Send traces with Docker Compose

This example runs [Jaeger](https://www.jaegertracing.io) next to the stack, and keeps the traces in its memory. If you have a collector already, skip the first step.

1. Add Jaeger in a file that an update leaves alone:

    ```yaml title="docker-compose.override.yml"
    services:
      jaeger:
        image: jaegertracing/jaeger:latest
        ports:
          - "127.0.0.1:16686:16686"
    ```

1. Name the collector. It must speak OTLP over HTTP, usually on port 4318:

    ```bash title=".env"
    OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318
    ```

1. Apply the change:

    ```bash
    docker compose up -d
    ```

1. Start a build. When it has ended, open `http://localhost:16686` on the server and look for the service `datenstrecke`.

### Send traces on Kubernetes

```yaml title="values.yaml"
config:
  OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector.monitoring:4318
```

### What a trace holds

| Span | Covers |
| --- | --- |
| `build` | The whole run, from when it was asked for to its end. All others are inside of it. |
| `request` | The request to the API that started the run. A run of a trigger has none. |
| `plan` | The plan, with the installation of the Python environment if there was none. |
| `step NAME` | One attempt of a step. A step that is retried, or that goes on after an approval, has one for each attempt. |

Each span has attributes that you can search for:

| Attribute | Meaning |
| --- | --- |
| `datenstrecke.run` | The ID of the run, as in the address of its page. |
| `datenstrecke.project`, `datenstrecke.trigger` | The project, and the trigger if one started the run. |
| `datenstrecke.environment` | `prod`, or `dev` for every branch. |
| `datenstrecke.outcome` | How it ended, such as `succeeded`, `built`, `reused`, `waiting`, `failed`, or `retried` for an attempt that comes again. |
| `datenstrecke.step`, `datenstrecke.step.type`, `datenstrecke.step.action`, `datenstrecke.step.attempt` | The name and the type of the step, what the plan wanted to do with it, and the number of the attempt. |
| `datenstrecke.pool` | The pool of the worker. |
| `error.type` | The kind of error that stopped an attempt. |

A span never holds a value of your data, SQL, the text of an error, a secret, or the name of a person. For the text of an error, look at the page of the run.

The log lines of the API and the workers about a run have the fields `trace_id` and `span_id`, so you get from a line to its trace and back.

### Variables

The API and the workers read the [usual variables](https://opentelemetry.io/docs/languages/sdk-configuration/) of OpenTelemetry. Docker Compose passes these on from `.env`. For others, add them to the services in `docker-compose.override.yml`.

| Variable | Default | Description |
| --- | --- | --- |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | The address of the collector. An empty value turns traces off. The protocol is always `http/protobuf`. |
| `OTEL_EXPORTER_OTLP_HEADERS` | | Headers for the collector, such as `Authorization=Bearer%20abc`. |
| `OTEL_SERVICE_NAME` | `datenstrecke` | The name of the service. |
| `OTEL_RESOURCE_ATTRIBUTES` | | More attributes for each span, such as `deployment.environment.name=production`. |
| `OTEL_TRACES_SAMPLER`, `OTEL_TRACES_SAMPLER_ARG` | `parentbased_always_on` | Which runs leave a trace. For one in ten, set `parentbased_traceidratio` and `0.1`. |

If the collector can't be reached, runs go on as usual. The log says that spans are missing.

## Errors in Sentry

[Sentry](https://sentry.io) collects errors of datenstrecke itself, groups them, and tells you about new ones. A server of your own works as well as their service.

It's off until you name a project. Until then, no code of Sentry is loaded, neither on the server nor in the browser.

[Usage data](usage-data.md) in PostHog has errors as well, but only from people who agree, without the text of the error, and without the workers.

### Set it up

1. In Sentry, create two projects: one for the platform **Django**, and one for **React**. Sentry shows a DSN for each, which is the address that errors go to. Skip the steps that change code.

1. Set both addresses:

    === "Docker Compose"

        ```bash title=".env"
        SENTRY_DSN=https://KEY@o0.ingest.sentry.io/1
        SENTRY_STUDIO_DSN=https://KEY@o0.ingest.sentry.io/2
        ```

    === "Kubernetes"

        ```yaml title="values.yaml"
        config:
          SENTRY_DSN: https://KEY@o0.ingest.sentry.io/1
          SENTRY_STUDIO_DSN: https://KEY@o0.ingest.sentry.io/2
        ```

    Each one works without the other. To keep the browsers of your people from talking to Sentry, leave out `SENTRY_STUDIO_DSN`.

1. Apply the change, such as with `docker compose up -d`.

To try it, send an error from the API. Replace `docker compose exec api` with `kubectl exec deploy/datenstrecke-api --` on Kubernetes:

```bash
docker compose exec api python manage.py shell -c "import structlog; structlog.get_logger('try').error('A test for Sentry')"
```

[Monitoring](configuration.md#monitoring) lists the variables for the environment and the release.

### What is reported

| Where | What |
| --- | --- |
| API | A request that ends in an error of the server, and each line of the log with the level `error`. |
| Workers | A bug in a step, a workflow, or a task in the background, and each line of the log with the level `error`. |
| Studio | An error in the browser, also when the page shows it as **This could not be loaded**. |

Errors of a project aren't reported, such as a failed step or a connection that refuses the password. The people of the project see those on the page of the run. To hear about them, use [notifications](../operate/notifications.md).

### What an event holds

An event has the error with its traceback, the release, and the environment. From the server, it also has the method and the address of the request, or the activity and the ID of the run, and the fields of the line in the log. From the Studio, it also has the browser, and the pages and requests before the error.

It never holds the name, the e-mail address, or the IP address of a person, the body or the query of a request, a cookie, or the value of a variable in the code.

!!! warning
    The text of an error can quote a value, such as an e-mail address that the database already has. The log of the server has the same text. Sentry can [remove such values](https://docs.sentry.io/security-legal-pii/scrubbing/) before it stores them.

### Read the lines of the Studio

The Studio comes with source maps, so that Sentry can show its code in place of the minified files. Sentry loads them from your installation. If it can't reach the installation from the internet, errors of the Studio still arrive, without readable lines.

## Related pages

- See [Pools](pools.md) to add workers to a pool in which work waits.
- See [Architecture](architecture.md) for what the services do.
