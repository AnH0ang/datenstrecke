import re
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import Page, Route, expect

from e2e.screenshots.pictures import open_page, resize, shot


def weeks_before(time: str, weeks: int) -> str:
    return (datetime.fromisoformat(time) - timedelta(weeks=weeks)).isoformat()


def test_versions_evaluation_and_explanations(page: Page) -> None:
    open_page(page, "/models/churn_model")
    shot(page, "model-versions", page.get_by_text("What it was trained from"))

    page.get_by_role("tab", name="Evaluation").click()
    page.get_by_role("button", name="Best f1").click()
    # The metrics above it are in the picture of the versions, and the matrix below it is not.
    threshold = page.get_by_text("From this probability on")
    threshold.evaluate("hint => hint.closest('[data-slot=card]').scrollIntoView()")
    shot(page, "model-evaluation", page.get_by_text("Confusion matrix"))

    page.get_by_role("tab", name="Explanations").click()
    shot(page, "model-explanations", page.get_by_text("Permutation importance"))


def test_what_if(page: Page) -> None:
    open_page(page, "/models/churn_model")
    tab = page.get_by_role("tab", name="What if")
    tab.click()
    page.get_by_role("button", name="Predict").click()
    expect(page.get_by_text("The model says")).to_be_visible(timeout=90_000)
    tab.evaluate("tab => tab.scrollIntoView()")
    shot(page, "model-what-if", page.get_by_text("What would change it?"))


def test_compare(page: Page) -> None:
    open_page(page, "/models/churn_model")
    boxes = page.get_by_role("checkbox", name=re.compile("Compare version"))
    expect(boxes).to_have_count(2)
    for box in boxes.all():
        box.check()
    page.get_by_role("tab", name="Compare").click()
    curve = page.get_by_text("ROC curve")
    curve.evaluate("title => title.closest('[data-slot=card]').scrollIntoView({ block: 'end' })")
    shot(page, "model-compare", curve)


def test_training(page: Page) -> None:
    # The example trains a single estimator. This is the answer for a train_auto transform on the same rows.
    answer = Path(__file__).with_name("training.json")
    page.route("**/models/churn_model/training?*", lambda route: route.fulfill(path=answer))
    open_page(page, "/models/churn_model")
    # Tall enough for the leaderboard and the plots below it.
    resize(page, 1345)
    page.get_by_role("tab", name="Training").click()
    shot(page, "model-training", page.get_by_text("Where the best trials lie"))


def test_drift(page: Page, playground: str) -> None:
    open_page(page, "/models/churn_model", "next-weeks", playground)
    page.get_by_role("tab", name="Drift").click()
    page.get_by_role("button", name=re.compile("^days_since_seen")).click()
    # Tall enough for the four parts of the page.
    resize(page, 1660)
    shot(page, "model-drift", page.get_by_text("Over the last builds").first)


def test_quality_over_time(page: Page, bikeshare: str) -> None:
    def spread_builds(route: Route) -> None:
        answer = route.fetch()
        quality = answer.json()
        for evaluation in quality["evaluations"]:
            for weeks, build in enumerate(reversed(evaluation["builds"])):
                build["built_at"] = weeks_before(build["built_at"], weeks)
        route.fulfill(response=answer, json=quality)

    def spread_versions(route: Route) -> None:
        answer = route.fetch()
        body = re.sub('(?<="built_at":")[^"]+', lambda time: weeks_before(time[0], 5), answer.text())
        route.fulfill(response=answer, body=body)

    # The forecasts of six weeks are made within a minute. Here each build is at the day that it was made for.
    page.route("**/models/demand_model/quality?*", spread_builds)
    # The first of them trained the model.
    page.route("**/models/demand_model?*", spread_versions)
    open_page(page, "/models/demand_model", "prod", bikeshare)
    page.get_by_role("tab", name="Quality").click()
    resize(page, 1230)
    shot(page, "model-quality", page.get_by_text("What was predicted before the truth was known"))


def test_clusters(page: Page, bikeshare: str) -> None:
    open_page(page, "/models/trip_kinds_model", "prod", bikeshare)
    resize(page, 1310)
    shot(page, "model-clusters", page.get_by_text("Evening commute").first)


def test_anomalies(page: Page, bikeshare: str) -> None:
    open_page(page, "/models/odd_trips_model", "prod", bikeshare)
    resize(page, 1204)
    shot(page, "model-anomalies", page.get_by_text("The strangest rows"))


def test_forecast(page: Page, bikeshare: str) -> None:
    open_page(page, "/models/station_outlook_model", project=bikeshare)
    # Tall enough for the chart, the steps to come and the backtests.
    resize(page, 1450)
    shot(page, "model-forecast", page.get_by_text("By distance"))
