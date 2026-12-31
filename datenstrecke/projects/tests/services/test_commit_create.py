import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import file_merge
from datenstrecke.projects.tests.utils import PATH, folder_of, hash_of, save


def test_a_save_is_formatted_and_committed(shop, owner):
    done = save(shop, owner, FLOW.replace("    type: query\n", "").replace(
        "    outputs: {data: totals}\n", "    outputs: {data: totals}   # sums\n    type: query\n"))  # fmt: skip
    assert done.changed
    text = done.files[0]["content"]
    assert text.index("type: query") < text.index("inputs: {data: orders}")
    assert "# sums" in text
    assert repositories.commit_list(folder_of("shop"), "work")[0].author == "Olga"


def test_the_same_text_makes_no_commit(shop, owner):
    assert not save(shop, owner, FLOW).changed


def test_main_is_protected(shop, owner):
    with pytest.raises(ApplicationError, match="through a publish"):
        save(shop, owner, FLOW, branch="main")


def test_a_stale_hash_is_refused_and_can_be_merged(shop, owner):
    base = hash_of()
    save(shop, owner, FLOW.replace("orders.parquet", "orders2.parquet"))
    mine = FLOW.replace("out/totals.parquet", "out/mine.parquet")
    with pytest.raises(ApplicationError) as caught:
        save(shop, owner, mine, base=base)
    assert caught.value.code == "stale_file"
    merged = file_merge(project=shop, branch="work", path=PATH, base_hash=base, content=mine)
    assert not merged["conflict"]
    assert "orders2.parquet" in merged["content"]
    assert "out/mine.parquet" in merged["content"]
    assert save(shop, owner, merged["content"], base=merged["base_hash"]).changed


def test_an_invalid_flow_is_refused_with_its_line(shop, owner):
    message = r"flows/main.yaml:17: sum_up: No dataset order. Did you mean orders\?"
    with pytest.raises(ApplicationError, match=message):
        save(shop, owner, FLOW.replace("inputs: {data: orders}", "inputs: {data: order}"))


@pytest.mark.parametrize("path", ["../x.yaml", "/etc/passwd", ".git/config", "a/../../b"])
def test_paths_stay_in_the_repository(shop, owner, path):
    with pytest.raises(ApplicationError, match="not a valid path"):
        save(shop, owner, "x", path=path, base=None)
