"""Owner, tags and the label for trust: what they say to others, and that they change nothing in a build."""

from datenstrecke.core.formatting import document_format
from datenstrecke.projects.tests.folders import Folder, flow
from datenstrecke.reports.reading import report_read

OLD = """\
orders: {connection: files, path: orders.parquet}
old_orders: {connection: files, path: old.parquet, trust: deprecated, instead: orders}
"""
READS = "keep: {type: query, inputs: {data: old_orders}, outputs: {data: kept}, ops: []}\n"


def found(datasets: str, transforms: str = "") -> list[tuple[str, str | None, str, str]]:
    diagnostics = flow(datasets, transforms).diagnostics
    return [(item.severity, item.node, item.field, item.message) for item in diagnostics]


def test_what_reads_a_deprecated_dataset_gets_a_warning() -> None:
    assert found(OLD) == []
    assert found(OLD, READS) == [
        ("warning", "keep", "inputs.data", "old_orders is deprecated. Use orders instead"),
    ]
    assert found(OLD.replace(", instead: orders", ""), READS)[0][3] == "old_orders is deprecated"


def test_the_transform_that_makes_the_replacement_may_read_the_old_one() -> None:
    old = "old_orders: {connection: files, path: old.parquet, trust: deprecated, instead: kept}\n"
    assert found(old, READS) == []


def test_a_check_that_compares_with_a_deprecated_dataset_gets_a_warning() -> None:
    kept = OLD.replace("trust: deprecated", "trust: deprecated, stored: true")
    datasets = kept + "kept: {checks: [{drift: {against: old_orders, max_psi: 0.2}}]}\n"
    reads = READS.replace("data: old_orders", "data: orders")
    assert found(datasets, reads) == [
        ("warning", "kept", "checks.0.drift.against", "old_orders is deprecated. Use orders instead"),
    ]


def test_a_check_that_looks_up_values_there_gets_a_warning() -> None:
    datasets = OLD + "kept: {checks: [{exists_in: {dataset: old_orders, columns: {id: id}}}]}\n"
    [warning] = [
        item for item in found(datasets, READS.replace("data: old_orders", "data: orders")) if "Use" in item[3]
    ]
    assert warning[:3] == ("warning", "kept", "checks.0.exists_in.dataset")


def test_a_report_that_shows_a_deprecated_dataset_gets_a_warning_and_its_numbers(folder: Folder) -> None:
    text = "datasets:\n  orders: {connection: files, path: orders.parquet, trust: deprecated, instead: kept}\n"
    folder.write("flows/main.yaml", f"{text}\ntransforms:\n  {READS.replace('data: old_orders', 'data: orders')}")
    items = "  - {type: table, dataset: orders}\n  - {type: table, query: SELECT * FROM orders}\n"
    folder.write("reports/sales.yaml", f"title: Sales\nitems:\n{items}  - {{type: table, dataset: kept}}\n")
    found = [(item.severity, item.file, item.field, item.message) for item in folder.check().diagnostics]
    message = "orders is deprecated. Use kept instead"
    assert found == [
        ("warning", "reports/sales.yaml", "items.0.dataset", message),
        ("warning", "reports/sales.yaml", "items.1.query", message),
    ]
    assert [item.error for item in report_read(folder.workspace(), "sales").items] == ["", "", ""]


def test_the_replacement_must_exist() -> None:
    assert found(OLD.replace("instead: orders", "instead: order"))[0] == (
        "warning", "old_orders", "instead", "No dataset order. Did you mean orders?",
    )  # fmt: skip
    assert "replacement of itself" in found(OLD.replace("instead: orders", "instead: old_orders"))[0][3]
    assert found("orders: {connection: files, path: a.csv, instead: other}")[0][3] == "instead needs trust: deprecated"


def test_the_labels_change_no_fingerprint(folder: Folder) -> None:
    datasets = "orders: {connection: files, path: orders.parquet, stored: true}\n  kept: {stored: true}"
    reads = READS.replace("data: old_orders", "data: orders")
    folder.write("flows/main.yaml", f"datasets:\n  {datasets}\n\ntransforms:\n  {reads}")
    before = folder.plan().fingerprints()
    labels = "owner: Anna, tags: [money], trust: certified, max_age: 26h, stored: true"
    folder.replace("flows/main.yaml", "path: orders.parquet, stored: true", f"path: orders.parquet, {labels}")
    folder.replace("flows/main.yaml", "kept: {stored: true}", f"kept: {{{labels}}}")
    assert {spec.owner for spec in folder.project().datasets.values()} == {"Anna"}
    assert folder.plan().fingerprints() == before


def test_the_labels_stand_after_the_description() -> None:
    text = "datasets:\n  a:\n    path: a.csv\n    trust: certified\n    owner: Anna\n    description: All of it\n"
    fields = [line.strip().split(":")[0] for line in document_format(text).splitlines()[2:]]
    assert fields == ["description", "owner", "trust", "path"]
