"""The Python code that the engine writes for a transform gives the rows that the engine itself gives."""

import json

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from tests.conftest import Folder
from tests.export.cases import CASES, TABLES, UNORDERED

PARAMS = "params: {salt: {type: string, default: s}, limit: {type: int, default: 2}}\n"
WIRED = {"data": "orders", "kinds": "kinds"}
TEN = [
    {"filter": {"where": "amount > 10 AND amount < ${params.limit} * 100", "rest": "small"}},
    {"join": {"with": "kinds", "on": ["kind"], "how": "left", "unmatched": "unknown"}},
    {"case": {"into": "size", "when": [{"if": "amount > 25", "then": "big"}], "otherwise": "not 'big'"}},
    {"with_columns": {"taxed": "amount * 1.19", "day": "CAST(${run.date} AS DATE)"}},
    {"fill_null": {"columns": ["label"], "value": "?"}},
    {"hash": {"columns": ["kind"], "salt": "${params.salt}"}},
    {"map_values": {"column": "size", "to": {"big": "large"}}},
    {"clip": {"columns": ["taxed"], "max": 40}},
    {"window": {"order": ["id"], "add": {"before": {"function": "lag", "column": "id"}}}},
    {"rename": {"taxed": "price"}},
    {"sort": ["id DESC"]},
]


def exported(folder: Folder, node: str, inputs: dict[str, pl.DataFrame]) -> pl.LazyFrame | dict[str, pl.LazyFrame]:
    """What the function that the engine writes makes of the inputs."""
    space: dict = {}
    exec(folder.export(node), space)
    return space[node](**{name: frame.lazy() for name, frame in inputs.items()})


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """One transform for every case. This build needs no Python at all."""
    folder = Folder(tmp_path_factory.mktemp("export") / "shop")
    folder.write("datenstrecke.yaml", f"version: 2\nproject: shop\n{PARAMS}")
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    (folder.root / "data").mkdir()
    for name, frame in TABLES.items():
        frame.write_parquet(folder.root / f"data/{name}.parquet")
    transforms = {
        f"case_{place}": {
            "type": "query",
            "inputs": wired(table, op),
            "outputs": {"data": f"found_{place}"},
            "ops": [op],
        }
        for place, (table, op) in enumerate(CASES)
    }
    datasets = {name: {"connection": "files", "path": f"{name}.parquet"} for name in TABLES}
    folder.write("flows/main.yaml", json.dumps({"datasets": datasets, "transforms": transforms}))
    failed = {node: result["error"] for node, result in folder.build().items() if result["status"] == "failed"}
    assert failed == {}
    return folder


def wired(table: str, op: dict) -> dict[str, str]:
    """The inputs that an op reads, each under the name of its table."""
    [settings] = op.values()
    others = settings.get("with", []) if isinstance(settings, dict) else []
    return {"data": table, **{name: name for name in ([others] if isinstance(others, str) else others)}}


@pytest.mark.parametrize(
    "place", [pytest.param(place, id=f"{next(iter(op))}-{place}") for place, (_, op) in enumerate(CASES)]
)
def test_the_code_of_an_op_gives_the_same_rows(built: Folder, place: int) -> None:
    table, op = CASES[place]
    inputs = {port: TABLES[name] for port, name in wired(table, op).items()}
    found = exported(built, f"case_{place}", inputs)
    assert isinstance(found, pl.LazyFrame)
    ordered = next(iter(op)) not in UNORDERED
    assert_frame_equal(built.frame(f"found_{place}"), found.collect(), check_row_order=ordered)


def test_every_op_has_a_case(shop: Folder) -> None:
    shop.write("flows/main.yaml", """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  one: {type: query, inputs: {data: orders}, outputs: {data: out}, ops: [{zzz: 1}]}
""")  # fmt: skip
    [(_, message)] = shop.problems()
    listed = message.split("one of: ")[1].split(", ")
    assert {next(iter(op)) for _, op in CASES} == set(listed)


def test_a_table_can_be_joined_by_distance_with_itself(shop: Folder) -> None:
    """Polars reads a file only once, and has to give both sides numbers of their own."""
    TABLES["spots"].write_parquet(shop.root / "data/spots.parquet")
    shop.write("flows/main.yaml", """\
datasets:
  spots: {connection: files, path: spots.parquet}
transforms:
  near:
    type: join_near
    inputs: {data: spots, other: spots}
    outputs: {data: pairs}
    at: [lat, lon]
    to: [lat, lon]
    keep: all
""")  # fmt: skip
    assert shop.statuses()["near"] == "built"


def test_the_code_of_many_ops_gives_every_output(shop: Folder) -> None:
    shop.write("datenstrecke.yaml", f"version: 2\nproject: shop\n{PARAMS}")
    datasets = {
        "orders": {"connection": "files", "path": "orders.parquet"},
        "kinds": {"connection": "files", "path": "kinds.csv"},
    }
    outputs = {"data": "prepared", "small": "small", "unknown": "unknown"}
    transform = {"type": "query", "inputs": WIRED, "outputs": outputs, "ops": TEN}
    shop.write("flows/main.yaml", json.dumps({"datasets": datasets, "transforms": {"prepare": transform}}))
    assert shop.statuses()["prepare"] == "built", shop.problems()
    inputs = {
        "data": pl.read_parquet(shop.root / "data/orders.parquet"),
        "kinds": pl.read_csv(shop.root / "data/kinds.csv"),
    }
    found = exported(shop, "prepare", inputs)
    assert isinstance(found, dict)
    assert set(found) == set(outputs)
    for port, dataset in outputs.items():
        assert_frame_equal(shop.frame(dataset), found[port].collect())
    assert shop.frame("prepared")["id"].to_list() == [4, 3, 2]


def test_the_code_of_a_statement_gives_the_same_rows(shop: Folder) -> None:
    shop.write("flows/main.yaml", """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  add_up:
    type: sql
    inputs: {o: orders}
    outputs: {data: totals}
    query: |
      SELECT kind, SUM(amount) AS total, CAST(${run.date} AS DATE) AS day
      FROM o GROUP BY kind ORDER BY total
""")  # fmt: skip
    assert shop.statuses()["add_up"] == "built", shop.problems()
    found = exported(shop, "add_up", {"o": pl.read_parquet(shop.root / "data/orders.parquet")})
    assert isinstance(found, pl.LazyFrame)
    assert_frame_equal(shop.frame("totals"), found.collect())
