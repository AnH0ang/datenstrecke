"""CSV and Excel files as programs in Germany write them, and what the options of a dataset make of them."""

from datetime import date
from io import BytesIO

import polars as pl
import pytest
import xlsxwriter

from datenstrecke.connections.types.excel_format import column_index, column_letters
from datenstrecke.connections.types.local import Local
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError

GERMAN = {"separator": ";", "decimal_comma": True, "thousands": "."}
SALES = "Kunde;Umsatz;Menge\nMüller;1.234,50;12\nBäcker;89,90;1\nÖzdemir;;40\n"


@pytest.fixture
def files(tmp_path):
    return Local(root=str(tmp_path))


def read(files, content, name="sales.csv", **options):
    """The rows of one file, which is written first."""
    path = f"{files.root}/{name}"
    with open(path, "wb") as file:
        file.write(content)
    return files.scan(Place(path=name, options=options)).collect()


def workbook(**sheets):
    """Each sheet is a mapping of a cell to the row that starts there."""
    content = BytesIO()
    with xlsxwriter.Workbook(content, {"in_memory": True, "default_date_format": "dd.mm.yyyy"}) as book:
        for name, rows in sheets.items():
            sheet = book.add_worksheet(name)
            for cell, values in rows.items():
                sheet.write_row(cell, values)
    return content.getvalue()


def test_numbers_with_points_between_the_thousands_are_numbers(files):
    rows = read(files, SALES.encode(), **GERMAN)
    assert rows.schema == {"Kunde": pl.String, "Umsatz": pl.Float64, "Menge": pl.Int64}
    assert rows["Umsatz"].to_list() == [1234.5, 89.9, None]


@pytest.mark.parametrize(
    ("options", "text", "number"),
    [
        ({"thousands": ","}, '"1,234.50"', 1234.5),
        ({"thousands": "'"}, "1'234.50", 1234.5),
        ({"thousands": " ", "decimal_comma": True}, '"1\xa0234,50"', 1234.5),
        ({"thousands": ".", "decimal_comma": True}, "-1.234.567", -1234567),
    ],
)
def test_other_countries_write_them_differently(files, options, text, number):
    assert read(files, f"a,b\n{text},x\n".encode(), **options)["a"].to_list() == [number]


def test_text_and_columns_with_a_type_of_their_own_stay(files):
    content = b"code;version;amount\n01067;1.5;1.234\n10115;2.0;980\n"
    rows = read(files, content, **GERMAN, schema_overrides={"code": "String"})
    assert rows.rows() == [("01067", "1.5", 1234.0), ("10115", "2.0", 980.0)]


def test_a_number_that_fits_only_later_is_an_error(files):
    content = ("a\n" + "1.000,5\n" * 200 + "none\n").encode()
    with pytest.raises(pl.exceptions.PolarsError, match="none"):
        read(files, content, **GERMAN)


@pytest.mark.parametrize("encoding", ["cp1252", "cp850", "utf-16"])
def test_other_encodings_are_read(files, encoding):
    rows = read(files, SALES.encode(encoding), **GERMAN, encoding=encoding)
    assert rows["Kunde"].to_list() == ["Müller", "Bäcker", "Özdemir"]
    assert rows["Umsatz"].to_list() == [1234.5, 89.9, None]


def test_names_for_utf_8_are_still_streamed(files):
    assert read(files, SALES.encode("utf-8-sig"), **GERMAN, encoding="utf-8").columns == ["Kunde", "Umsatz", "Menge"]
    assert "�" in read(files, SALES.encode("cp1252"), **GERMAN, encoding="utf8-lossy")["Kunde"][0]


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"encoding": "klingon"}, "There is no encoding klingon"),
        ({"encoding": "ascii"}, "The file is not written in ascii"),
        ({"thousands": "x"}, "thousands is one of ',', ' ', \"'\" here"),
        ({"thousands": ",", "decimal_comma": True}, "thousands is one of '.', ' ', \"'\" here"),
    ],
)
def test_options_that_can_not_be_meant_are_refused(files, options, message):
    with pytest.raises(DefinitionError) as error:
        read(files, SALES.encode(), separator=";", **options)
    assert message in error.value.message


@pytest.mark.parametrize("encoding", ["utf8", "cp1252"])
def test_several_files_say_where_their_rows_are_from(files, encoding):
    for month, amount in (("10", "1.234,50"), ("11", "89,90")):
        read(files, f"Käufer;Umsatz\nA;{amount}\n".encode(encoding), f"{month}.csv", **GERMAN, encoding=encoding)
    place = Place(path="*.csv", file_column="file", options={**GERMAN, "encoding": encoding})
    assert files.scan(place).collect().rows() == [("A", 1234.5, "10.csv"), ("A", 89.9, "11.csv")]
    # As when only one of them has changed, with the types of the rows that are kept.
    types = {"Käufer": pl.String, "Umsatz": pl.Float64, "file": pl.String}
    assert files.scan_each(place, ["10.csv"], types).collect().rows() == [("A", 1234.5, "10.csv")]


TABLE = {
    "C2": ["Umsatz im Oktober"],
    "C5": ["Kunde", "Datum", "Umsatz"],
    "C6": ["Müller", date(2026, 10, 1), 1234.5],
    "C7": ["Bäcker", date(2026, 10, 2), 89.9],
    "C8": ["Summe", None, 1324.4],
    "C11": ["Quelle", "ERP"],
}


@pytest.mark.parametrize(
    ("cells", "columns", "height"),
    [
        ("C5", ["Kunde", "Datum", "Umsatz"], 4),
        # Column A is empty, and the letters count all the same.
        ("a5", ["Kunde", "Datum", "Umsatz"], 4),
        ("C5:E7", ["Kunde", "Datum", "Umsatz"], 2),
        ("D5:E", ["Datum", "Umsatz"], 4),
        ("C5:Z8", ["Kunde", "Datum", "Umsatz"], 3),
    ],
)
def test_a_table_can_be_anywhere_on_a_sheet(files, cells, columns, height):
    rows = read(files, workbook(Oktober=TABLE), "sales.xlsx", range=cells)
    assert (rows.columns, rows.height) == (columns, height)


def test_a_range_keeps_what_is_below_a_table_out_of_its_types(files):
    rows = read(files, workbook(Leer={}, Oktober=TABLE), "sales.xlsx", sheet_name="Oktober", range="C5:E7")
    assert rows.schema == {"Kunde": pl.String, "Datum": pl.Date, "Umsatz": pl.Float64}
    with pytest.raises(DefinitionError, match="range is a cell such as A3"):
        read(files, workbook(Oktober=TABLE), "sales.xlsx", range="row 5")


def test_columns_have_letters():
    assert [column_index(letters) for letters in ("A", "Z", "AA", "XFD")] == [0, 25, 26, 16383]
    assert [column_letters(index) for index in (0, 25, 26, 16383)] == ["A", "Z", "AA", "XFD"]
