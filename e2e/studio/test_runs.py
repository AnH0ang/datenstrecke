import re

from playwright.sync_api import Page, expect

from e2e.api import PROJECT, Api


def test_a_run_is_built_again_with_its_settings(page: Page, branch: str, api: Api) -> None:
    settings = {"params": {"train_start": "2026-06-01"}, "run_date": "2026-12-20", "force": True}
    run = api.build(branch, "features", **settings)
    page.goto(f"/projects/{PROJECT}/runs/{run}?env={branch}")
    page.get_by_role("button", name="Build again").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("train_start")).to_have_value("2026-06-01")
    expect(dialog.get_by_label("Date of the run")).to_have_value("2026-12-20")
    expect(dialog.get_by_role("switch")).to_be_checked()

    # One of them is changed before the start, and the others stay.
    dialog.get_by_label("train_start").fill("2026-07-01")
    with page.expect_response(re.compile("/build")) as started:
        dialog.get_by_role("button", name=re.compile(r"^Build \d+ steps?$")).click()
    again = started.value.json()
    assert {name: again[name] for name in settings} == {**settings, "params": {"train_start": "2026-07-01"}}
