"""Creates the sample projects that the tests and the pictures show, through the API of the running stack."""

from argparse import ArgumentParser
from collections.abc import Callable
from datetime import date, timedelta
from typing import NamedTuple

from playwright.sync_api import sync_playwright

from e2e.api import BIKES, PROJECT, STACK, UNBUILT, Api, sign_in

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
    """A service account that may edit the flows of the project."""
    account = api.post(f"{api.project}/service-accounts/create", {"name": "colleague"})["id"]
    roles = {role["name"]: role["id"] for role in api.get(f"{api.project}/members")["roles"]}
    member = {"kind": "service", "principal": account, "role": roles["developer"]}
    api.post(f"{api.project}/members/create", member)
    token = {"name": "commit", "scopes": ["flow:read", "flow:write"]}
    secret = api.post(f"{api.project}/service-accounts/{account}/tokens", token)["secret"]
    assert api.context.browser
    context = api.context.browser.new_context(base_url=STACK, extra_http_headers={"Authorization": f"Bearer {secret}"})
    return Api(context, api.project.removeprefix("/projects/"))


class Sample(NamedTuple):
    template: str
    description: str
    fill: Callable[[Api], None]


SAMPLES = {
    PROJECT: Sample("churn", "Weekly churn scores for the retention team.", churn),
    BIKES: Sample("bikeshare", "Demand, repairs and tickets of a city bike share.", bikeshare),
    UNBUILT: Sample("churn", "A copy of the example to try things out.", playground),
}


def create(api: Api, slug: str) -> None:
    """All or nothing: a project that is there is complete."""
    sample = SAMPLES[slug]
    api.post("/projects/create", {"slug": slug, "template": sample.template, "description": sample.description})
    try:
        sample.fill(api)
    except BaseException:
        # Also when somebody presses Ctrl+C. The project is the one from above, so nothing else is lost.
        delete(api, slug)
        raise


def delete(api: Api, slug: str) -> None:
    # A run that waits for an approval would wait for ever.
    for env in [branch["environment"] for branch in api.get(f"{api.project}/branches")["branches"]]:
        for run in api.get(f"{api.project}/runs", env=env, status="queued,running")["results"]:
            api.post(f"{api.project}/runs/{run['id']}/cancel", check=False, env=env)
    api.post(f"{api.project}/delete", {"confirm": slug})


def main() -> None:
    parser = ArgumentParser(prog="just seed", description=f"{__doc__} A project that exists stays as it is.")
    parser.add_argument("projects", nargs="*", choices=SAMPLES, metavar="project", help=", ".join(SAMPLES))
    parser.add_argument("--fresh", action="store_true", help="delete them first, with everything in them")
    options = parser.parse_args()
    with sync_playwright() as playwright:
        context = playwright.chromium.launch().new_context(base_url=STACK)
        sign_in(context)
        existing = {project["slug"] for project in Api(context).get("/projects")["projects"]}
        for slug in options.projects or SAMPLES:
            api = Api(context, slug)
            if slug in existing and not options.fresh:
                print(f"{slug} exists already")
                continue
            if slug in existing:
                delete(api, slug)
            print(f"{slug} is being built. This takes a few minutes", flush=True)
            create(api, slug)
            print(f"{slug} is ready", flush=True)


if __name__ == "__main__":
    main()
