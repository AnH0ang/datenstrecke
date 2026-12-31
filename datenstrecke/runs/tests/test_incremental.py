"""A dataset of files that reads only what has changed gives the same rows as one that reads everything."""

import os
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.connections.types.formats import format_known
from datenstrecke.connections.types.local import Local
from datenstrecke.connections.types.place import Place
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.runs.executor import Manifest

FLOW = """\
datasets:
  sales:
    connection: files
    path: sales/*.csv
    file_column: file
    incremental: true
"""


@pytest.fixture
def sales(folder: Folder) -> Folder:
    folder.write("flows/main.yaml", FLOW)
    for day, amount in (("01", 1), ("02", 2), ("03", 3)):
        put(folder, day, f"id,amount\n{day},{amount}\n")
    return folder


def put(folder: Folder, day: str, text: str) -> None:
    """A file with a time of its own, because two that are written at once can have the same one."""
    folder.write(f"data/sales/{day}.csv", text)
    path = folder.root / f"data/sales/{day}.csv"
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1_000_000_000))


def built(folder: Folder, dataset: str = "sales", **options: object) -> tuple[Manifest, pl.DataFrame]:
    assert folder.build([dataset], **options)[dataset] == "built"  # type: ignore[arg-type]
    manifest = folder.workspace().snapshot(dataset)
    assert manifest
    return manifest, folder.local().store().scan(manifest).collect()


def counted(manifest: Manifest) -> tuple[int, int, int]:
    assert manifest.files
    return manifest.files.read, manifest.files.kept, manifest.files.gone


def everything(folder: Folder, path: str = "sales/*.csv") -> pl.DataFrame:
    return Local(root=str(folder.root / "data")).scan(Place(path=path, file_column="file")).collect()


def test_only_new_and_changed_files_are_read(sales: Folder) -> None:
    manifest, rows = built(sales)
    assert counted(manifest) == (3, 0, 0)
    assert rows.equals(everything(sales))
    assert not sales.plan().work
    put(sales, "02", "id,amount\n02,20\n02,21\n")
    put(sales, "00", "id,amount\n00,0\n")
    Path(sales.root / "data/sales/03.csv").unlink()
    manifest, rows = built(sales)
    assert counted(manifest) == (2, 1, 1)
    # The rows are in the order of the files again.
    assert rows["amount"].to_list() == [0, 1, 20, 21]
    assert rows.equals(everything(sales))


def test_files_that_stayed_are_not_opened(sales: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    built(sales)
    put(sales, "04", "id,amount\n04,4\n")
    opened, scan = [], pl.scan_csv
    monkeypatch.setattr(pl, "scan_csv", lambda source, **options: opened.append(source) or scan(source, **options))
    built(sales)
    assert {Path(path).name for paths in opened for path in paths} == {"04.csv"}


def test_a_file_that_only_went_away_takes_its_rows_along(sales: Folder) -> None:
    built(sales)
    Path(sales.root / "data/sales/01.csv").unlink()
    manifest, rows = built(sales)
    assert counted(manifest) == (0, 2, 1)
    assert rows["amount"].to_list() == [2, 3]


@pytest.mark.parametrize(
    ("text", "count", "kind"),
    [
        # Numbers with a comma would not fit into the rows from before, so everything gets the wider type.
        ("id,amount\n04,4.5\n", (4, 0, 0), pl.Float64),
        # A column that is new or missing changes the whole table.
        ("id,amount,note\n04,4,x\n", (4, 0, 0), pl.Int64),
        ("id,amount\n04,4\n", (1, 3, 0), pl.Int64),
    ],
)
def test_other_columns_mean_reading_everything(sales: Folder, text: str, count: tuple, kind: type) -> None:
    built(sales)
    put(sales, "04", text)
    if "note" in text:
        # Polars refuses files with other columns, and it does so here too.
        assert sales.build(["sales"]) == {"sales": "failed"}
        return
    manifest, rows = built(sales)
    assert counted(manifest) == count
    assert rows.schema["amount"] == kind
    assert rows.equals(everything(sales))


def test_a_narrower_type_is_read_as_the_one_from_before(sales: Folder) -> None:
    """A code that starts with zeros is text because of another file. It must not lose them."""
    put(sales, "01", "id,amount\nA1,1.5\n")
    built(sales)
    put(sales, "04", "id,amount\n007,4\n")
    manifest, rows = built(sales)
    assert counted(manifest) == (1, 3, 0)
    assert rows["id"].to_list()[-1] == "007"
    assert rows["amount"].to_list() == [1.5, 2.0, 3.0, 4.0]
    assert rows.equals(everything(sales))


def test_a_forced_build_reads_everything(sales: Folder) -> None:
    built(sales)
    assert counted(built(sales, force=True)[0]) == (3, 0, 0)
    put(sales, "02", "id,amount\n02,20\n")
    assert counted(built(sales, force=True)[0]) == (3, 0, 0)


def test_files_that_are_read_in_another_way_are_read_again(sales: Folder) -> None:
    built(sales)
    sales.replace("flows/main.yaml", "file_column: file", "file_column: file\n    options: {skip_rows_after_header: 0}")
    assert counted(built(sales)[0]) == (3, 0, 0)
    # Another pattern finds other files. The rows of the ones that it shares with the old one stay.
    sales.replace("flows/main.yaml", "sales/*.csv", "sales/*[12].csv")
    assert counted(built(sales)[0]) == (0, 2, 1)


def test_a_failed_check_keeps_the_changes_for_the_next_build(sales: Folder) -> None:
    sales.write("flows/main.yaml", FLOW + "    checks:\n      - expr: amount <= 10\n")
    built(sales)
    put(sales, "04", "id,amount\n04,400\n")
    assert sales.build(["sales"]) == {"sales": "failed"}
    put(sales, "04", "id,amount\n04,4\n")
    manifest, rows = built(sales)
    assert counted(manifest) == (1, 3, 0)
    assert rows["amount"].to_list() == [1, 2, 3, 4]


@pytest.mark.parametrize("suffix", ["parquet", "ndjson", "arrow", "json", "xlsx", "avro"])
def test_every_format_that_names_its_files(folder: Folder, suffix: str) -> None:
    known = format_known(f"x.{suffix}")
    assert known
    folder.write("flows/main.yaml", FLOW.replace("*.csv", f"*.{suffix}"))
    files = Local(root=str(folder.root / "data"))
    for day in ("1", "2"):
        files.sink(pl.LazyFrame({"id": [day], "amount": [1.5]}), Place(path=f"sales/{day}.{suffix}"))
    built(folder)
    files.sink(pl.LazyFrame({"id": ["3"], "amount": [2.5]}), Place(path=f"sales/3.{suffix}"))
    manifest, rows = built(folder)
    assert counted(manifest) == (1, 2, 0)
    assert rows.equals(everything(folder, f"sales/*.{suffix}"))


def test_a_sign_in_the_name_of_a_file_is_no_pattern(sales: Folder) -> None:
    put(sales, "[04]", "id,amount\n04,4\n")
    assert built(sales)[1]["amount"].sum() == 10


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("    file_column: file\n", "", "incremental needs file_column"),
        ("incremental: true", "incremental: true\n    stored: false", "so there has to be one"),
    ],
)
def test_what_it_needs_is_said_before_a_build(sales: Folder, old: str, new: str, message: str) -> None:
    sales.replace("flows/main.yaml", old, new)
    assert message in sales.project().diagnostics[0].message


def test_a_dataset_that_is_written_reads_no_files(folder: Folder) -> None:
    text = "transforms:\n  copy: {type: sync, inputs: {data: orders}, outputs: {data: out}}\ndatasets:\n"
    source = "  orders: {connection: files, path: orders.parquet}\n"
    out = "  out: {connection: files, path: out.csv, file_column: file, incremental: true}\n"
    folder.write("flows/main.yaml", text + source + out)
    assert "incremental reads files, but copy writes out" in folder.check().diagnostics[0].message


def test_a_table_that_is_a_folder_cannot_tell(folder: Folder) -> None:
    Local(root=str(folder.root / "data")).sink(pl.LazyFrame({"id": [1]}), Place(path="lake", format="delta"))
    folder.write(
        "flows/main.yaml", FLOW.replace("sales/*.csv", "lake").replace("file_column", "format: delta\n    file_column")
    )
    assert any("does not say which file" in item.message for item in folder.check().diagnostics)
