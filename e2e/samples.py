"""The sample projects that the tests and the pictures show. The fixtures in conftest.py create them through the API."""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from tempfile import gettempdir
from typing import NamedTuple

import httpx
from filelock import FileLock

from e2e.api import STACK, Api

# The branch that a new project opens on. Each sample has one.
BRANCH = "first-steps"
SCORES = "    path: ml/churn_scores.parquet\n"


def churn(api: Api) -> None:
    """The project that the documentation walks through."""
    # New scores wait for a person in prod.
    api.branch("approval-gate")
    approval = f"{SCORES}    checks:\n      - approval: prod\n"
    message = "Ask for an approval before new scores reach prod"
    api.edit("approval-gate", "flows/model.yaml", SCORES, approval, message)
    api.post(f"{api.project}/merges", {"branch": "approval-gate"})
    hook = {"kind": "webhook", "url": "https://hooks.example.com/ml-alerts"}
    api.post(f"{api.project}/channels/ml-alerts", hook)

    # The branch has two runs, and one commit to publish.
    api.branch(BRANCH)
    api.build(BRANCH)
    largest = ("ORDER BY churn_rate DESC", "ORDER BY customers DESC")
    api.edit(BRANCH, "flows/features.yaml", *largest, "List the largest plans first")
    api.build(BRANCH)

    api.build("prod", end="waiting")


def bikeshare(api: Api) -> None:
    """The larger example, with a use for every feature."""
    # One forecast for each of the last weeks, as if somebody had built it on that day.
    for weeks in (5, 4, 3, 2, 1):
        day = str(date.today() - timedelta(weeks=weeks))
        known = {"known_until": f"{day}T23:59:59"}
        api.build("prod", "demand_forecast", "forecast_quality", run_date=day, params=known)
    # Everything but the work orders, which wait for a person.
    files = ["demand_forecast", "demand_history", "busiest_stations", "odd_trips", "ticket_priorities"]
    tables = ["forecast_quality", "demand_evaluation", "kind_figures", "bike_risks", "report_figures"]
    api.build("prod", *files, *tables)
    api.branch(BRANCH)
    api.build(BRANCH)
    # The addresses are made up. Nothing is built in prod after them, so nothing is sent there.
    api.post(f"{api.project}/channels/operations", {"kind": "slack", "url": "https://hooks.example.com/operations"})
    api.post(f"{api.project}/channels/workshop", {"kind": "email", "target": "workshop@example.com"})


def playground(api: Api) -> None:
    """A second copy of the small example. `prod` and the first branch are never built, the other branches show more."""
    # A second person looks at a branch before it is published.
    api.branch("second-person")
    review = ("params:\n", "review:\n  publish: true\n\nparams:\n")
    api.edit("second-person", "datenstrecke.yaml", *review, "Ask a second person before a branch is published")
    api.post(f"{api.project}/merges", {"branch": "second-person"})

    # The administrator can approve this branch, because the commit is of somebody else.
    api.branch("spend-per-visit")
    drop = "      - drop: [email, signup_date, last_seen]\n"
    visits = f"{drop}      - with_columns:\n          spend_per_visit: spend / GREATEST(n_events, 1)\n"
    colleague(api).edit("spend-per-visit", "flows/features.yaml", drop, visits, "Add the spend of a visit")

    # The model of today goes on scoring in the coming weeks, and the time since the last visit drifts.
    api.branch("next-weeks")
    drift = f"{SCORES}    checks:\n      - drift: {{against: churn_model, max_psi: 0.2, warn: 0.1}}\n"
    message = "Warn when the customers drift away from the training data"
    api.edit("next-weeks", "flows/model.yaml", SCORES, f"{drift}        severity: warn\n", message)
    # A window of its own, so that the first branch finds nothing that is built already.
    window = {"train_start": str(date.today() - timedelta(days=365))}
    for weeks in range(5):
        api.build("next-weeks", "churn_scores", run_date=str(date.today() + timedelta(weeks=weeks)), params=window)

    # A customer has several rows here, which the check of the dataset refuses.
    api.branch("events-by-kind")
    kinds = ("by: [customer_id]", "by: [customer_id, kind]")
    api.edit("events-by-kind", "flows/features.yaml", *kinds, "Count the events of each kind")
    api.build("events-by-kind", "features", end="failed")
    api.branch(BRANCH)


def colleague(api: Api) -> Api:
    """Another person, who may edit the flows of the project. What a service account commits would count as a commit of
    the administrator, who makes its token."""
    account = {"email": "colleague@example.com", "password": "also-only-for-e2e"}
    client = httpx.Client(base_url=STACK, timeout=200)
    client.get("/sign-in")
    # The account outlives a project that could not be completed.
    Api(client).post("/account/create", {"name": "Kim Colleague", **account}, check=False)
    Api(client).post("/session/create", account)
    roles = {role["name"]: role["id"] for role in api.get(f"{api.project}/members")["roles"]}
    member = {"kind": "person", "principal": account["email"], "role": roles["developer"]}
    api.post(f"{api.project}/members/create", member)
    return Api(client, api.project.removeprefix("/projects/"))


class Sample(NamedTuple):
    template: str
    description: str
    fill: Callable[[Api], None]


SAMPLES = {
    "churn": Sample("churn", "Weekly churn scores for the retention team.", churn),
    "bikeshare": Sample("bikeshare", "Demand, repairs and tickets of a city bike share.", bikeshare),
    "playground": Sample("churn", "A copy of the example to try things out.", playground),
}


def sample(api: Api, slug: str) -> str:
    """Creates a project for the first test that asks for it. The other pytest workers wait until it is complete."""
    with FileLock(Path(gettempdir(), f"datenstrecke-e2e-{slug}.lock")):
        if slug not in {project["slug"] for project in api.get("/projects")["projects"]}:
            create(Api(api.client, slug), slug)
    return slug


def create(api: Api, slug: str) -> None:
    template, description, fill = SAMPLES[slug]
    api.post("/projects/create", {"slug": slug, "template": template, "description": description})
    try:
        fill(api)
    except BaseException:
        # All or nothing: a project that is there is complete.
        api.post(f"{api.project}/delete", {"confirm": slug})
        raise
