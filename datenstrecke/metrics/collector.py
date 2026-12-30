from collections.abc import Iterable

from prometheus_client.core import GaugeMetricFamily, SummaryMetricFamily
from prometheus_client.registry import Collector

from datenstrecke.metrics.selectors import pool_count_list, run_count_list


class StateCollector(Collector):
    """What the database and Temporal know, read anew for each answer. So every process and replica says the same."""

    def collect(self) -> Iterable[GaugeMetricFamily | SummaryMetricFamily]:
        labels = ["project", "environment", "status"]
        runs = GaugeMetricFamily("datenstrecke_runs", "Runs by state, of prod and of all branches", labels=labels)
        durations = SummaryMetricFamily(
            "datenstrecke_run_duration_seconds", "Seconds that finished runs have taken", labels=labels
        )
        for count in run_count_list():
            values = [count.project, count.environment, count.status]
            runs.add_metric(values, count.runs)
            if count.finished:
                durations.add_metric(values, count_value=count.finished, sum_value=count.seconds)
        yield runs
        yield durations

        pools = pool_count_list()
        yield GaugeMetricFamily(
            "datenstrecke_workflow_service_up",
            "Whether Temporal answers. Without it there are no numbers of pools",
            value=pools is not None,
        )
        workers = GaugeMetricFamily("datenstrecke_pool_workers", "Workers seen in the last minutes", labels=["pool"])
        running = GaugeMetricFamily("datenstrecke_pool_running_steps", "Steps that run now", labels=["pool"])
        waiting = GaugeMetricFamily(
            "datenstrecke_pool_waiting_tasks", "Tasks that wait for a free worker", labels=["pool"]
        )
        for pool in pools or []:
            workers.add_metric([pool.pool], pool.workers)
            running.add_metric([pool.pool], pool.running)
            waiting.add_metric([pool.pool], pool.waiting)
        yield from (workers, running, waiting)
