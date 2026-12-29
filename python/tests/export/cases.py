"""Every op at least once, with the table that it works on."""

from datetime import date, datetime
from typing import Any

import polars as pl

WEST = "POLYGON ((13.0 52.0, 13.4 52.0, 13.4 53.0, 13.0 53.0, 13.0 52.0))"
SOUTH = '{"type": "Polygon", "coordinates": [[[11, 48], [12, 48], [12, 49], [11, 49], [11, 48]]]}'
OBJECTS = ['{"a": 1, "b": {"c": "x"}, "d": "2026-01-02"}', '{"a": "no", "e": true}', "{", None]

TABLES = {
    "left": pl.DataFrame({"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9]}),
    "right": pl.DataFrame({"k": ["a", "c"], "w": [10, 20], "t": [0, 6]}),
    "numbers": pl.DataFrame({"g": ["x", "x", "x", "y"], "n": [1.0, 2.0, 9.0, None], "m": [10, 20, 30, 40]}),
    "texts": pl.DataFrame({"s": [" Anna  Bo ", "é-1", "", None], "d": ["24.12.2026", "2026-12-25", "soon", None]}),
    "days": pl.DataFrame({"at": [datetime(2026, 12, 26, 15), None], "start": [date(2026, 10, 31), date(2026, 1, 1)]}),
    "spots": pl.DataFrame(
        {"spot": ["gate", "tower", "far"], "lat": [52.5163, 52.5208, 48.1], "lon": [13.3777, 13.4094, 11.6]}
    ),
    "sights": pl.DataFrame({"sight": ["dome", "zoo"], "lat": [52.519, 48.0975], "lon": [13.401, 11.5545]}),
    "areas": pl.DataFrame({"area": ["west", "south"], "shape": [WEST, SOUTH]}),
    "places": pl.DataFrame({"place": ["Opra", "central  STATION", "Zoo", "Opra", None]}),
    "stations": pl.DataFrame({"name": ["Central Station", "Opera", "Operetta"]}),
    "sides": pl.DataFrame({"what": ["a", "b"], "p": [1, 2], "q": [3, 4]}),
    "objects": pl.DataFrame({"j": OBJECTS}),
    "structs": pl.DataFrame({"j": [{"a": 1, "b": "x"}]}),
    "lists": pl.DataFrame({"x": [[1, 2], [3]], "n": ["one", "two"]}),
    "many": pl.DataFrame({"id": range(1_000), "g": ["a"] * 900 + ["b"] * 100}),
}  # fmt: skip

UNORDERED = {"group_by", "unpivot", "pivot"}
"""Polars promises no order of the rows for these."""

WINDOW = {
    "number": {"function": "row_number"},
    "before": {"function": "lag", "column": "m"},
    "after": {"function": "lead", "column": "m"},
    "up": {"function": "difference", "column": "m"},
    "run": {"function": "running_sum", "column": "n"},
    "mean": {"function": "running_mean", "column": "m"},
    "two": {"function": "moving_max", "column": "n", "rows": 2},
    "size": {"function": "count"},
    "part": {"function": "share", "column": "m"},
    "all": {"function": "sum", "column": "m"},
}
PARTS = ["date", "year", "quarter", "week", "weekday", "weekend", "day_of_year", "hour"]
WHEN = [{"if": "n > 5", "then": "big"}, {"if": "n > 1", "then": {"expr": "g"}}]
DOUBLED = [{"if": "m > 10 * ${params.limit}", "then": "${params.limit}"}]
FIELDS = {"a": "Int64", "b.c": "String", "d": "Date", "e": "Boolean"}
OVER = {"on": "g", "on_columns": ["x"], "index": ["g"], "values": ["n", "m"], "aggregate": ["sum", "len"]}
AT = {"at": ["lat", "lon"], "to": ["lat", "lon"]}

CASES: list[tuple[str, dict[str, Any]]] = [
    ("left", {"select": ["v", "k"]}),
    ("numbers", {"select": {"type": "text"}}),
    ("left", {"drop": ["t", "v"]}),
    ("numbers", {"drop": {"type": "number", "except": ["n"]}}),
    ("left", {"rename": {"k": "key"}}),
    ("left", {"filter": "v > 1"}),
    ("left", {"with_columns": {"v": "v + 1", "w": "v * 2"}}),
    ("left", {"cast": {"v": "Float64", "t": "String"}}),
    ("left", {"sort": ["v DESC NULLS LAST"]}),
    ("left", {"unique": {"by": ["k"]}}),
    ("left", {"unique": {"by": ["k"], "count": "n"}}),
    ("left", {"unique": {"count": "n"}}),
    ("left", {"drop_nulls": ["v"]}),
    ("left", {"fill_null": {"columns": ["v"], "value": 0}}),
    ("left", {"fill_null": {"columns": ["v"], "strategy": "forward"}}),
    ("left", {"limit": 1}),
    ("lists", {"explode": ["x"]}),
    ("left", {"group_by": {"by": ["k"], "agg": {"n": "COUNT(*)", "s": "SUM(v)"}}}),
    ("left", {"join": {"with": "right", "on": ["k"], "how": "left"}}),
    ("left", {"join": {"with": "right", "on": ["k"], "how": "anti"}}),
    ("left", {"join": {"with": "right", "left_on": ["k"], "right_on": ["k"], "how": "inner", "suffix": "_2"}}),
    ("left", {"join_asof": {"with": "right", "on": "t"}}),
    ("left", {"concat": {"with": ["right"], "how": "diagonal"}}),
    ("left", {"unpivot": {"on": ["v", "t"], "index": ["k"]}}),
    ("left", {"pivot": {"on": "k", "on_columns": ["a", "b"], "index": ["t"], "values": "v"}}),
    ("numbers", {"pivot": {"on": "m", "index": ["g"], "values": "n"}}),
    ("numbers", {"pivot": OVER}),
    ("sides", {"transpose": {"names": "what", "into": "side"}}),
    ("numbers", {"case": {"into": "c", "when": WHEN, "otherwise": "?"}}),
    ("numbers", {"case": {"into": "n", "when": DOUBLED}}),
    ("numbers", {"map_values": {"column": "m", "to": {"10": 1, "40": None}}}),
    ("numbers", {"map_values": {"column": "g", "to": {"x": "ex"}, "otherwise": "other", "into": "h"}}),
    ("numbers", {"bin": {"column": "n", "edges": [2, 5], "into": "b"}}),
    ("numbers", {"bin": {"column": "m", "equal": 3, "labels": ["l", "m", "h"], "into": "b"}}),
    ("numbers", {"bin": {"column": "m", "quantiles": 2, "into": "b"}}),
    ("numbers", {"scale": {"columns": ["n", "m"], "method": "min_max"}}),
    ("numbers", {"scale": {"columns": ["n"], "suffix": "_z"}}),
    ("numbers", {"scale": {"columns": ["m"], "method": "robust"}}),
    ("numbers", {"clip": {"columns": {"type": "number"}, "min": 2, "max": 20}}),
    ("numbers", {"round": {"columns": ["n"], "decimals": 1}}),
    ("numbers", {"outliers": {"columns": ["n"], "factor": 0.5}}),
    ("numbers", {"outliers": {"columns": ["n"], "method": "deviation", "factor": 1, "action": "null"}}),
    ("numbers", {"outliers": {"columns": ["n", "m"], "factor": 0.5, "action": "clip", "by": ["g"]}}),
    ("numbers", {"outliers": {"columns": ["n"], "factor": 0.5, "action": "drop"}}),
    ("numbers", {"across": {"columns": {"name": "^[nm]$"}, "expression": "{column} * 2", "name": "twice_{column}"}}),
    ("numbers", {"window": {"by": ["g"], "order": ["m DESC"], "add": WINDOW}}),
    ("left", {"window": {"order": ["k"], "add": {"r": {"function": "rank"}, "d": {"function": "dense_rank"}}}}),
    ("numbers", {"window": {"add": {"before": {"function": "lag", "column": "m", "rows": 2}}}}),
    ("numbers", {"top": {"rows": 1, "by": ["g"], "order": "m DESC"}}),
    ("numbers", {"top": {"rows": 2, "order": ["n DESC NULLS LAST"]}}),
    ("numbers", {"sample": {"rows": 1, "by": ["g"], "seed": 1}}),
    ("many", {"sample": {"fraction": 0.1, "seed": 4}}),
    (
        "texts",
        {
            "clean_text": {
                "columns": ["s"],
                "single_spaces": True,
                "case": "upper",
                "accents": "remove",
                "empty": "null",
            }
        },
    ),
    ("texts", {"replace": {"columns": ["s"], "find": "n", "to": "$1"}}),
    ("texts", {"replace": {"columns": ["s"], "find": "É-1", "to": "$", "match": "whole", "ignore_case": True}}),
    ("texts", {"replace": {"columns": ["s"], "find": "([a-z])n", "to": "${1}+", "match": "pattern"}}),
    ("texts", {"split_column": {"column": "d", "by": ".", "into": ["day", "rest"]}}),
    ("texts", {"extract": {"column": "d", "pattern": r"^(\d+)\.(\d+)", "into": ["day", "month"]}}),
    ("texts", {"parse_dates": {"columns": ["d"], "formats": ["%d.%m.%Y", "%Y-%m-%d"]}}),
    ("texts", {"hash": {"columns": ["s"], "salt": "it's ${params.salt}"}}),
    ("texts", {"mask": {"columns": ["d"], "last": 4, "suffix": "_hidden"}}),
    ("texts", {"mask": {"columns": ["s"], "character": "$"}}),
    ("days", {"date_parts": {"column": "at", "parts": PARTS, "prefix": ""}}),
    ("days", {"date_diff": {"from": "start", "to": "${run.date}", "into": "age"}}),
    ("days", {"date_diff": {"from": "start", "to": "at", "unit": "month", "into": "age"}}),
    ("spots", {"distance": {"from": ["lat", "lon"], "to": [52.5163, 13.3777], "unit": "m", "into": "way"}}),
    ("objects", {"unpack": {"column": "j", "fields": FIELDS, "prefix": "j_"}}),
    ("structs", {"unpack": {"column": "j"}}),
    ("spots", {"join_near": {"with": "sights", **AT, "within": 3, "keep": "all", "how": "inner"}}),
    ("spots", {"join_near": {"with": "sights", **AT, "unit": "mi", "into": "miles"}}),
    ("spots", {"join_area": {"with": "areas", "at": ["lat", "lon"], "area": "shape"}}),
    ("places", {"join_fuzzy": {"with": "stations", "on": "place", "to": "name"}}),
]
