"""A look at a file finds the options that read it."""

from datetime import date

import polars as pl
import pytest

from datenstrecke.connections.tests.types.test_file_formats import TABLE, workbook
from datenstrecke.connections.types.database import Database
from datenstrecke.connections.types.formats import format_of
from datenstrecke.connections.types.local import Local
from datenstrecke.connections.types.looks import START, file_look
from datenstrecke.connections.types.looks.csv_look import csv_look
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError

SALES = (
    "Kunde;PLZ;Datum;Umsatz\n"
    "Müller;01067;01.10.2026;1.234,50\n"
    "Bäcker;10115;02.10.2026;89,90\n"
    "Özdemir;80331;31.10.2026;12.000,00\n"
)
GERMAN = {"separator": ";", "decimal_comma": True, "thousands": ".", "try_parse_dates": True}


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "cp850", "utf-16"])
def test_a_german_export_is_read_without_a_setting(encoding):
    content = SALES.encode(encoding)
    look = csv_look(content)
    codes = {"schema_overrides": {"PLZ": "String"}}
    written = {} if encoding.startswith("utf-8") else {"encoding": encoding}
    assert look.options == {**GERMAN, **codes, **written}
    rows = format_of("sales.csv").read(content, look.options).collect()
    assert rows.row(0) == ("Müller", "01067", date(2026, 10, 1), 1234.5)


def test_titles_above_a_table_are_left_out():
    content = f'Umsatzbericht;;;\n"Erstellt\nvon Hand";02.11.2026;;\n\n{SALES}Summe;;;13.324,40\n'.encode()
    look = csv_look(content)
    # The second title goes over two lines, and the empty one counts as well.
    assert (look.header, look.options["skip_lines"]) == (5, 4)
    assert [line.number for line in look.lines][:5] == [1, 2, 4, 5, 6]
    rows = format_of("sales.csv").read(content, look.options).collect()
    assert rows.columns == ["Kunde", "PLZ", "Datum", "Umsatz"]
    assert rows["Umsatz"].to_list()[-1] == 13324.4


@pytest.mark.parametrize(
    ("text", "options"),
    [
        ("id,amount\n1,2.5\n2,1234.75\n", {}),
        ("id,day\n1,2026-10-01\n", {"try_parse_dates": True}),
        ('id,amount\n1,"1,234.50"\n2,"12"\n', {"thousands": ","}),
        ('id,amount\n1,"89,90"\n', {"decimal_comma": True, "thousands": "."}),
        ("id;amount\n1;1'234.50\n", {"separator": ";", "thousands": "'"}),
        ("id\tamount\n1\t2.5\n", {"separator": "\t"}),
        ("id|amount\n1|2.5\n", {"separator": "|"}),
        # 980 has no point, so the others are thousands.
        ("id;staff\n1;1.234\n2;980\n", {"separator": ";", "decimal_comma": True, "thousands": "."}),
        # The other column shows that a point is for decimals here.
        ("lat;share\n1.234;0.5\n980;0.25\n", {"separator": ";"}),
        ("only\none\ncolumn\n", {}),
        ("", {}),
        ("\n\n", {}),
    ],
)
def test_only_what_a_file_needs_becomes_an_option(text, options):
    assert csv_look(text.encode()).options == options


@pytest.mark.parametrize("day", ["01/02/2026", "01.02.26", "3-4-26"])
def test_dates_with_two_meanings_stay_text(day):
    assert "try_parse_dates" not in csv_look(f"a;b\n{day};01.10.2026\n".encode()).options


def test_numbers_with_two_meanings_are_named():
    assert csv_look(b"place;lat\na;52.520\nb;48.137\n").unsure == ["lat"]
    assert csv_look(b"place,lat\na,52.520\nb,48.137\n").unsure == []
    assert csv_look(b"place;lat;sum\na;52.520;1,5\n").unsure == []


def test_a_file_of_tabs_needs_no_separator(tmp_path):
    (tmp_path / "sales.tsv").write_text("a\tb\n1\t2\n")
    assert file_look(Local(root=str(tmp_path)), Place(path="sales.tsv")).options == {}


def test_a_long_file_is_cut_between_two_lines(tmp_path):
    line = "Müller;1.234,50\n".encode()
    (tmp_path / "long.csv").write_bytes(b"Kunde;Umsatz\n" + line * (START // len(line) + 10))
    look = file_look(Local(root=str(tmp_path)), Place(path="long.csv"))
    assert look.options == {"separator": ";", "decimal_comma": True, "thousands": "."}


def test_a_sheet_says_where_its_table_starts(tmp_path):
    (tmp_path / "sales.xlsx").write_bytes(workbook(Oktober=TABLE, November={"A1": ["Kunde"], "A2": ["Müller"]}))
    files = Local(root=str(tmp_path))
    first = file_look(files, Place(path="*.xlsx"))
    assert (first.options, first.sheet, first.sheets) == ({"range": "C5"}, "Oktober", ["Oktober", "November"])
    assert (first.header, first.letters, first.lines[1].cells) == (5, ["C", "D", "E"], ["Umsatz im Oktober", "", ""])
    rows = files.scan(Place(path="sales.xlsx", options=first.options)).collect()
    assert rows.columns == ["Kunde", "Datum", "Umsatz"]
    second = file_look(files, Place(path="sales.xlsx", options={"sheet_name": "November"}))
    assert (second.options, second.sheet) == ({"sheet_name": "November"}, "November")
    with pytest.raises(DefinitionError, match=r"No sheet Mai\. There are Oktober, November"):
        file_look(files, Place(path="sales.xlsx", options={"sheet_name": "Mai"}))


def test_an_empty_sheet_has_nothing_to_say(tmp_path):
    (tmp_path / "empty.xlsx").write_bytes(workbook(Leer={}))
    look = file_look(Local(root=str(tmp_path)), Place(path="empty.xlsx"))
    assert (look.options, look.lines, look.sheets) == ({}, [], ["Leer"])


def test_other_places_have_nothing_to_look_at(tmp_path):
    pl.DataFrame({"a": [1]}).write_parquet(tmp_path / "rows.parquet")
    files = Local(root=str(tmp_path))
    assert file_look(files, Place(path="rows.parquet")).lines == []
    with pytest.raises(DefinitionError, match=r"No file at none\.csv"):
        file_look(files, Place(path="none.csv"))
    with pytest.raises(DefinitionError, match="A database connection holds no files"):
        file_look(Database(url="sqlite://"), Place(path="rows.csv"))
