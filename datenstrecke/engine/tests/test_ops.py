import json
from datetime import date, datetime
from hashlib import sha256

import polars as pl
import pytest
from polars.testing import assert_frame_equal
from pydantic import ValidationError

import datenstrecke as ds
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.ops.kit import Kit

CONTEXT = Context(run_date=date(2026, 12, 26), params={"salt": "s", "limit": 2})
LEFT = pl.LazyFrame({"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9]})
RIGHT = pl.LazyFrame({"k": ["a", "c"], "w": [10, 20], "t": [0, 6]})

NUMBERS = pl.LazyFrame({"g": ["x", "x", "x", "y"], "n": [1.0, 2.0, 9.0, None], "m": [10, 20, 30, 40]})
TEXTS = pl.LazyFrame({"s": [" Anna  Bo ", "é-1", "", None], "d": ["24.12.2026", "2026-12-25", "soon", None]})
DAYS = pl.LazyFrame({"at": [datetime(2026, 12, 26, 15, 30), None], "start": [date(2026, 10, 31), date(2026, 1, 1)]})
FEES = pl.LazyFrame({"k": ["a", "a", "b"], "low": [0, 3, 0], "high": [2, 9, 4], "fee": [1.0, 2.0, 3.0]})
EVENTS = pl.LazyFrame(
    {
        "g": ["x", "x", "x", "y", "y"],
        "at": [datetime(2026, 1, 1, 9), datetime(2026, 1, 1, 7), datetime(2026, 1, 4, 1), datetime(2026, 1, 2), None],
        "n": [1, 2, 6, 5, 9],
    }
)
LINKS = pl.LazyFrame(
    {
        "u": [
            "HTTPS://anna:secret@Shop.Example.com:8443/a/b?q=gr%C3%BCn+tea&utm_source=mail&q2=1#top",
            "shop.example.com?utm_source=",
            "/only/path?x=1",
            "no address",
            None,
        ],
        "m": [" Anna.Bo@Mail.Example.COM ", "a@b", "x@y@z.de", "", None],
    }
)
LISTS = pl.LazyFrame({"l": [["b", None, "a"], [], None], "n": [[2, 3], [10], []]})
SPOTS = pl.LazyFrame(
    {"spot": ["gate", "tower", "far"], "lat": [52.5163, 52.5208, 48.1], "lon": [13.3777, 13.4094, 11.6]}
)

WEST = "POLYGON ((13.0 52.0, 13.4 52.0, 13.4 53.0, 13.0 53.0, 13.0 52.0))"
SOUTH = '{"type": "Polygon", "coordinates": [[[11, 48], [12, 48], [12, 49], [11, 49], [11, 48]]]}'

# Polars promises no row order for these.
UNORDERED = {"group_by", "unpivot"}

CASES = [
    ({"select": ["v", "k"]}, {"v": [1, None, 3], "k": ["a", "b", "a"]}),
    ({"drop": ["t", "v"]}, {"k": ["a", "b", "a"]}),
    ({"rename": {"k": "key"}}, {"key": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9]}),
    ({"filter": "v > 1"}, {"k": ["a"], "v": [3], "t": [9]}),
    ({"with_columns": {"v": "v + 1", "w": "v * 2"}},
     {"k": ["a", "b", "a"], "v": [2, None, 4], "t": [1, 5, 9], "w": [2, None, 6]}),
    ({"sort": ["v DESC NULLS LAST"]}, {"k": ["a", "a", "b"], "v": [3, 1, None], "t": [9, 1, 5]}),
    ({"unique": {"by": ["k"]}}, {"k": ["a", "b"], "v": [1, None], "t": [1, 5]}),
    ({"drop_nulls": ["v"]}, {"k": ["a", "a"], "v": [1, 3], "t": [1, 9]}),
    ({"fill_null": {"columns": ["v"], "value": 0}}, {"k": ["a", "b", "a"], "v": [1, 0, 3], "t": [1, 5, 9]}),
    ({"fill_null": {"columns": ["v"], "strategy": "forward"}}, {"k": ["a", "b", "a"], "v": [1, 1, 3], "t": [1, 5, 9]}),
    ({"limit": 1}, {"k": ["a"], "v": [1], "t": [1]}),
    ({"group_by": {"by": ["k"], "agg": {"n": "COUNT(*)", "s": "SUM(v)"}}}, {"k": ["a", "b"], "n": [2, 1], "s": [4, None]}),  # noqa: E501
    ({"join": {"with": "r", "on": ["k"], "how": "left"}},
     {"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9], "w": [10, None, 10], "t_right": [0, None, 0]}),
    ({"join": {"with": "r", "on": ["k"], "how": "anti"}}, {"k": ["b"], "v": [None], "t": [5]}),
    ({"join_asof": {"with": "r", "on": "t"}},
     {"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9], "k_right": ["a", "a", "c"], "w": [10, 10, 20]}),
    ({"concat": {"with": ["r"], "how": "diagonal"}},
     {"k": ["a", "b", "a", "a", "c"], "v": [1, None, 3, None, None], "t": [1, 5, 9, 0, 6],
      "w": [None, None, None, 10, 20]}),
    ({"unpivot": {"on": ["v", "t"], "index": ["k"]}},
     {"k": ["a", "b", "a"] * 2, "variable": ["v"] * 3 + ["t"] * 3, "value": [1, None, 3, 1, 5, 9]}),
    ({"pivot": {"on": "k", "on_columns": ["a", "b"], "index": ["t"], "values": "v"}},
     {"t": [1, 5, 9], "a": [1, None, 3], "b": pl.Series([None, None, None], dtype=pl.Int64)}),
]  # fmt: skip


COLUMN_CASES = [
    (
        NUMBERS,
        {
            "case": {
                "into": "c",
                "when": [{"if": "n > 5", "then": "big"}, {"if": "n > 1", "then": {"expr": "g"}}],
                "otherwise": "?",
            }
        },
        {"c": ["?", "x", "big", "?"]},
    ),
    (
        NUMBERS,
        {"case": {"into": "n", "when": [{"if": "m > 10 * ${params.limit}", "then": "${params.limit}"}]}},
        {"n": [None, None, 2, 2]},
    ),
    (NUMBERS, {"map_values": {"column": "m", "to": {"10": 1, "40": None}}}, {"m": [1, 20, 30, None]}),
    (
        NUMBERS,
        {"map_values": {"column": "g", "to": {"x": "ex"}, "otherwise": "other", "into": "h"}},
        {"h": ["ex"] * 3 + ["other"]},
    ),
    (NUMBERS, {"bin": {"column": "n", "edges": [2, 5], "into": "b"}}, {"b": ["under 2", "2 to 5", "5 and over", None]}),
    (
        NUMBERS,
        {"bin": {"column": "m", "equal": 3, "labels": ["l", "m", "h"], "into": "b"}},
        {"b": ["l", "m", "h", "h"]},
    ),
    (NUMBERS, {"bin": {"column": "m", "quantiles": 2, "into": "b"}}, {"b": ["1", "2", "2", "2"]}),
    (
        NUMBERS,
        {"scale": {"columns": ["n", "m"], "method": "min_max"}},
        {"n": [0, 0.125, 1, None], "m": [0, 1 / 3, 2 / 3, 1]},
    ),
    (
        NUMBERS,
        {"scale": {"columns": ["n"], "suffix": "_z"}},
        {"n": [1, 2, 9, None], "n_z": [-0.688247, -0.458831, 1.147079, None]},
    ),
    (NUMBERS, {"scale": {"columns": ["m"], "method": "robust"}}, {"m": [-1, -1 / 3, 1 / 3, 1]}),
    (
        NUMBERS,
        {"clip": {"columns": {"type": "number"}, "min": 2, "max": 20}},
        {"n": [2, 2, 9, None], "m": [10, 20, 20, 20]},
    ),
    (NUMBERS, {"round": {"columns": ["n"], "decimals": 1}}, {"n": [1, 2, 9, None]}),
    (NUMBERS, {"outliers": {"columns": ["n"], "factor": 0.5}}, {"n_outlier": [False, False, True, None]}),
    (
        NUMBERS,
        {"outliers": {"columns": ["n"], "method": "deviation", "factor": 1, "action": "null"}},
        {"n": [1, 2, None, None]},
    ),
    (
        NUMBERS,
        {"outliers": {"columns": ["n", "m"], "factor": 0.5, "action": "clip", "by": ["g"]}},
        {"n": [1, 2, 7.5, None], "m": [10, 20, 30, 40]},
    ),
    (
        NUMBERS,
        {"across": {"columns": {"name": "^[nm]$"}, "expression": "{column} * 2", "name": "twice_{column}"}},
        {"twice_n": [2, 4, 18, None], "twice_m": [20, 40, 60, 80]},
    ),
    (
        NUMBERS,
        {
            "window": {
                "by": ["g"],
                "order": ["m DESC"],
                "add": {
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
                },
            }
        },
        {
            "number": [3, 2, 1, 1],
            "before": [20, 30, None, None],
            "after": [None, 10, 20, None],
            "up": [-10, -10, None, None],
            "run": [12, 11, 9, None],
            "mean": [20, 25, 30, 40],
            "two": [2, 9, 9, None],
            "size": [3, 3, 3, 1],
            "part": [1 / 6, 1 / 3, 1 / 2, 1],
            "all": [60, 60, 60, 40],
        },
    ),
    (
        LEFT,
        {"window": {"order": ["k"], "add": {"r": {"function": "rank"}, "d": {"function": "dense_rank"}}}},
        {"r": [1, 3, 1], "d": [1, 2, 1]},
    ),
    (
        NUMBERS,
        {"window": {"add": {"before": {"function": "lag", "column": "m", "rows": 2}}}},
        {"before": [None, None, 10, 20]},
    ),
    (
        TEXTS,
        {
            "clean_text": {
                "columns": ["s"],
                "single_spaces": True,
                "case": "upper",
                "accents": "remove",
                "empty": "null",
            }
        },
        {"s": ["ANNA BO", "E-1", None, None]},
    ),
    (TEXTS, {"replace": {"columns": ["s"], "find": "n", "to": "$1"}}, {"s": [" A$1$1a  Bo ", "é-1", "", None]}),
    (
        TEXTS,
        {"replace": {"columns": ["s"], "find": "É-1", "to": "$", "match": "whole", "ignore_case": True}},
        {"s": [" Anna  Bo ", "$", "", None]},
    ),
    (
        TEXTS,
        {"replace": {"columns": ["s"], "find": "([a-z])-", "to": "${1}+", "match": "pattern"}},
        {"s": [" Anna  Bo ", "é-1", "", None]},
    ),
    (
        TEXTS,
        {"split_column": {"column": "d", "by": ".", "into": ["day", "rest"]}},
        {"day": ["24", "2026-12-25", "soon", None], "rest": ["12.2026", None, None, None]},
    ),
    (
        TEXTS,
        {"extract": {"column": "d", "pattern": r"^(\d+)\.(\d+)", "into": ["day", "month"]}},
        {"day": ["24", None, None, None], "month": ["12", None, None, None]},
    ),
    (
        TEXTS,
        {"parse_dates": {"columns": ["d"], "formats": ["%d.%m.%Y", "%Y-%m-%d"]}},
        {"d": [date(2026, 12, 24), date(2026, 12, 25), None, None]},
    ),
    (
        TEXTS,
        {"hash": {"columns": ["s"], "salt": "${params.salt}"}},
        {"s": [sha256(f"s{text}".encode()).hexdigest() for text in (" Anna  Bo ", "é-1", "")] + [None]},
    ),
    (
        TEXTS,
        {"mask": {"columns": ["d"], "last": 4, "suffix": "_hidden"}},
        {"d_hidden": ["******2026", "******2-25", "****", None]},
    ),
    (TEXTS, {"mask": {"columns": ["s"], "character": "$"}}, {"s": ["$" * 10, "$$$", "", None]}),
    (
        DAYS,
        {
            "date_parts": {
                "column": "at",
                "parts": ["date", "year", "quarter", "week", "weekday", "weekend", "day_of_year", "hour"],
                "prefix": "",
            }
        },
        {
            "date": [date(2026, 12, 26), None],
            "year": [2026, None],
            "quarter": [4, None],
            "week": [52, None],
            "weekday": [6, None],
            "weekend": [True, None],
            "day_of_year": [360, None],
            "hour": [15, None],
        },
    ),
    (DAYS, {"date_diff": {"from": "start", "to": "${run.date}", "into": "age"}}, {"age": [56, 359]}),
    (DAYS, {"date_diff": {"from": "start", "to": "at", "unit": "month", "into": "age"}}, {"age": [2, None]}),
    # The last Saturday of October, and New Year's Day, which counts because nobody knows the holidays here.
    (
        DAYS,
        {"date_diff": {"from": "start", "to": "${run.date}", "unit": "working_day", "into": "age"}},
        {"age": [40, 257]},
    ),
    (DAYS, {"date_diff": {"from": "at", "to": "start", "unit": "working_day", "into": "age"}}, {"age": [-40, None]}),
    (
        DAYS,
        {"date_shift": {"column": "start", "by": 1, "unit": "working_day", "into": "due"}},
        {"due": [date(2026, 11, 2), date(2026, 1, 2)]},
    ),
    (
        DAYS,
        {"date_shift": {"column": "start", "by": -1, "unit": "working_day"}},
        {"start": [date(2026, 10, 30), date(2025, 12, 31)]},
    ),
    (
        DAYS,
        {"date_shift": {"column": "start", "by": 0, "unit": "working_day"}},
        {"start": [date(2026, 10, 31), date(2026, 1, 1)]},
    ),
    (
        DAYS,
        {"date_shift": {"column": "start", "by": -8, "unit": "month"}},
        {"start": [date(2026, 2, 28), date(2025, 5, 1)]},
    ),
    (DAYS, {"date_shift": {"column": "at", "by": 1, "unit": "week"}}, {"at": [datetime(2027, 1, 2, 15, 30), None]}),
    (
        pl.LazyFrame({"d": [date(2026, 12, 24)] * 4, "n": [2, -1, 0, None]}),
        {"date_shift": {"column": "d", "by": "n", "unit": "working_day", "into": "due"}},
        {"due": [date(2026, 12, 28), date(2026, 12, 23), date(2026, 12, 24), None]},
    ),
    (
        NUMBERS,
        {"fill_null": {"columns": ["n"], "strategy": "median", "suffix": "_known"}},
        {"n_known": [1, 2, 9, 2]},
    ),
    (
        pl.LazyFrame({"g": ["x", "x", "x", "y", "y"], "n": [1, 4, None, None, 7], "s": ["b", "b", None, None, "a"]}),
        {"fill_null": {"columns": ["n", "s"], "strategy": "mode", "by": ["g"]}},
        {"n": [1, 4, 1, 7, 7], "s": ["b", "b", "b", "a", "a"]},
    ),
    (NUMBERS, {"fill_null": {"columns": ["n"], "strategy": "forward", "by": ["g"]}}, {"n": [1, 2, 9, None]}),
    (
        LINKS,
        {
            "url_parts": {
                "column": "u",
                "parts": ["scheme", "host", "port", "path", "query", "fragment"],
                "params": ["q", "utm_source"],
                "prefix": "",
            }
        },
        {
            "scheme": ["https", None, None, None, None],
            "host": ["shop.example.com", "shop.example.com", None, None, None],
            "port": [8443, None, None, None, None],
            "path": ["/a/b", None, "/only/path", None, None],
            "query": ["q=gr%C3%BCn+tea&utm_source=mail&q2=1", "utm_source=", "x=1", None, None],
            "fragment": ["top", None, None, None, None],
            "q": ["grün tea", None, None, None, None],
            "utm_source": ["mail", "", None, None, None],
        },
    ),
    (LINKS, {"url_parts": {"column": "u", "params": ["x"]}}, {"u_x": [None, None, "1", None, None]}),
    (
        LINKS,
        {"email_parts": {"column": "m"}},
        {"m_name": ["Anna.Bo", None, None, None, None], "m_domain": ["mail.example.com", None, None, None, None]},
    ),
    (LISTS, {"from_list": {"column": "l", "take": "length", "into": "many"}}, {"many": [3, 0, None]}),
    (LISTS, {"from_list": {"column": "l", "take": "text"}}, {"l": ["b, a", "", None]}),
    (LISTS, {"from_list": {"column": "n", "take": "text", "separator": "/"}}, {"n": ["2/3", "10", ""]}),
    (LISTS, {"from_list": {"column": "n", "take": "first", "into": "one"}}, {"one": [2, 10, None]}),
    (LISTS, {"from_list": {"column": "n", "take": "last"}}, {"n": [3, 10, None]}),
    (LISTS, {"from_list": {"column": "n", "take": "contains", "value": 3}}, {"n": [True, False, False]}),
    (
        LISTS,
        {"from_list": {"column": "n", "take": "sorted", "descending": True, "into": "down"}},
        {"down": [[3, 2], [10], []]},
    ),
    (
        SPOTS,
        {"distance": {"from": ["lat", "lon"], "to": [52.5163, 13.3777], "unit": "m", "into": "way"}},
        {"way": [0, 2202.5, 506_996]},
    ),
    (
        pl.LazyFrame({"j": ['{"a": 1, "b": {"c": "x"}, "d": "2026-01-02"}', '{"a": "no", "e": true}', "{", None]}),
        {
            "unpack": {
                "column": "j",
                "fields": {"a": "Int64", "b.c": "String", "d": "Date", "e": "Boolean"},
                "prefix": "j_",
            }
        },
        {
            "j_a": [1, None, None, None],
            "j_b_c": ["x", None, None, None],
            "j_d": [date(2026, 1, 2), None, None, None],
            "j_e": [None, True, None, None],
        },
    ),
    (pl.LazyFrame({"j": [{"a": 1, "b": "x"}]}), {"unpack": {"column": "j"}}, {"a": [1], "b": ["x"]}),
]
"""Ops that keep the rows, with the columns that they change or add."""

ROW_CASES = [
    (NUMBERS, {"filter": {"where": "n > 1", "rest": "small"}}, {"g": ["x", "x"], "n": [2, 9], "m": [20, 30]}),
    (NUMBERS, {"top": {"rows": 1, "by": ["g"], "order": "m DESC"}}, {"g": ["x", "y"], "n": [9, None], "m": [30, 40]}),
    (NUMBERS, {"top": {"rows": 2, "order": ["n DESC NULLS LAST"]}}, {"g": ["x", "x"], "n": [9, 2], "m": [30, 20]}),
    (NUMBERS, {"drop": {"type": "number", "except": ["n"]}}, {"g": ["x", "x", "x", "y"], "n": [1, 2, 9, None]}),
    (NUMBERS, {"select": {"type": "text"}}, {"g": ["x", "x", "x", "y"]}),
    (
        NUMBERS,
        {"outliers": {"columns": ["n"], "factor": 0.5, "action": "drop"}},
        {"g": ["x", "x", "y"], "n": [1, 2, None], "m": [10, 20, 40]},
    ),
    (NUMBERS, {"sample": {"rows": 1, "by": ["g"], "seed": 1}}, {"g": ["x", "y"], "n": [1, None], "m": [10, 40]}),
    (LEFT, {"unique": {"by": ["k"], "count": "n"}}, {"k": ["a", "b"], "v": [1, None], "t": [1, 5], "n": [2, 1]}),
    (LEFT, {"unique": {"count": "n"}}, {"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9], "n": [1, 1, 1]}),
    (
        NUMBERS,
        {"pivot": {"on": "m", "index": ["g"], "values": "n"}},
        {"g": ["x", "y"], "10": [1, None], "20": [2, None], "30": [9, None], "40": [None, None]},
    ),
    (
        NUMBERS,
        {"pivot": {"on": "g", "on_columns": ["x"], "index": ["g"], "values": ["n", "m"], "aggregate": ["sum", "len"]}},
        {"g": ["x", "y"], "n_x_sum": [12, 0], "m_x_sum": [60, 0], "n_x_len": [3, 0], "m_x_len": [3, 0]},
    ),
    (
        pl.LazyFrame({"what": ["a", "b"], "p": [1, 2], "q": [3, 4]}),
        {"transpose": {"names": "what", "into": "side"}},
        {"side": ["p", "q"], "a": [1, 3], "b": [2, 4]},
    ),
    (
        SPOTS,
        {
            "join_near": {
                "with": "spots",
                "at": ["lat", "lon"],
                "to": ["lat", "lon"],
                "within": 3,
                "keep": "all",
                "how": "inner",
            }
        },
        {
            "spot": ["gate", "gate", "tower", "tower", "far"],
            "lat": [52.5163, 52.5163, 52.5208, 52.5208, 48.1],
            "lon": [13.3777, 13.3777, 13.4094, 13.4094, 11.6],
            "distance": [0, 2.2025, 2.2025, 0, 0],
            "spot_right": ["gate", "tower", "gate", "tower", "far"],
            "lat_right": [52.5163, 52.5208, 52.5163, 52.5208, 48.1],
            "lon_right": [13.3777, 13.4094, 13.3777, 13.4094, 11.6],
        },
    ),
    (
        SPOTS,
        {"join_area": {"with": "areas", "at": ["lat", "lon"], "area": "shape"}},
        {
            "spot": ["gate", "tower", "far"],
            "lat": [52.5163, 52.5208, 48.1],
            "lon": [13.3777, 13.4094, 11.6],
            "area": ["west", None, "south"],
            "shape": [WEST, None, SOUTH],
        },
    ),
    (
        LEFT,
        {"join": {"with": "fees", "on": ["k"], "where": [{"column": "v", "is": "between", "to": ["low", "high"]}]}},
        {"k": ["a", "a"], "v": [1, 3], "t": [1, 9], "low": [0, 3], "high": [2, 9], "fee": [1, 2]},
    ),
    (
        LEFT,
        {
            "join": {
                "with": "r",
                "where": [
                    {"column": "t", "is": "greater", "to": "t"},
                    {"column": "t", "is": "within", "to": "t", "tolerance": 3},
                ],
                "how": "left",
                "suffix": "_there",
            }
        },
        {
            "k": ["a", "b", "a"],
            "v": [1, None, 3],
            "t": [1, 5, 9],
            "k_there": ["a", None, "c"],
            "w": [10, None, 20],
            "t_there": [0, None, 6],
        },
    ),
    (
        LEFT,
        {
            "join": {
                "with": "fees",
                "left_on": ["k"],
                "right_on": ["k"],
                "where": [{"column": "v", "is": "at_least", "to": "low"}, {"column": "v", "is": "less", "to": "high"}],
                "how": "anti",
            }
        },
        {"k": ["b"], "v": [None], "t": [5]},
    ),
    (
        LEFT,
        {"join": {"with": "fees", "where": [{"column": "t", "is": "at_most", "to": "low"}], "how": "semi"}},
        {"k": ["a"], "v": [1], "t": [1]},
    ),
    (LEFT, {"compare_rows": {"with": "older"}}, {"k": ["b"], "v": [None], "t": [5]}),
    (LEFT, {"compare_rows": {"with": "older", "keep": "only_here"}}, {"k": ["a", "a"], "v": [1, 3], "t": [1, 9]}),
    (
        EVENTS,
        {
            "resample": {
                "column": "at",
                "by": ["g"],
                "values": {
                    "n": {"aggregate": "mean", "fill": "linear"},
                },
            }
        },
        {
            "g": ["x", "x", "x", "x", "y"],
            "at": [datetime(2026, 1, day) for day in (1, 2, 3, 4, 2)],
            "n": [1.5, 3, 4.5, 6, 5],
        },
    ),
    (
        EVENTS.filter(pl.col("g") == "x"),
        {"resample": {"column": "at", "every": "month", "values": {"n": {"aggregate": "first"}}}},
        {"at": [datetime(2026, 1, 1)], "n": [2]},
    ),
    (
        pl.LazyFrame({"d": [date(2026, 1, 31), date(2026, 3, 1)], "n": [1, 2], "m": [3, 4]}),
        {
            "resample": {
                "column": "d",
                "every": "month",
                "values": {"n": {"aggregate": "sum", "fill": "zero"}, "m": {"aggregate": "last", "fill": "forward"}},
            }
        },
        {"d": [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)], "n": [1, 0, 2], "m": [3, 3, 4]},
    ),
    (
        pl.LazyFrame({"place": ["Opra", "central  STATION", "Zoo", "Opra", None]}),
        {"join_fuzzy": {"with": "stations", "on": "place", "to": "name"}},
        {
            "place": ["Opra", "central  STATION", "Zoo", "Opra", None],
            "similarity": [6 / 11, 1, None, 6 / 11, None],
            "name": ["Opera", "Central Station", None, "Opera", None],
        },
    ),
]
"""Ops that choose, add or reshape rows, with the whole result."""

INPUTS = {
    "r": RIGHT,
    "spots": SPOTS,
    "areas": pl.LazyFrame({"area": ["west", "south"], "shape": [WEST, SOUTH]}),
    "stations": pl.LazyFrame({"name": ["Central Station", "Opera", "Operetta"]}),
    "fees": FEES,
    "older": pl.LazyFrame({"t": [5, 1], "k": ["b", "a"], "v": [None, 2]}),
}
WHOLE = [(LEFT, *case) for case in CASES] + ROW_CASES
ALL = WHOLE + COLUMN_CASES
IDS = [next(iter(definition)) for _, definition, _ in ALL]


@pytest.mark.parametrize(("frame", "definition", "expected"), WHOLE, ids=IDS[: len(WHOLE)])
def test_op(frame: pl.LazyFrame, definition: dict, expected: dict) -> None:
    op = BaseOp.parse(definition)
    found = op.apply(frame, INPUTS, CONTEXT).collect()
    ordered = op.tag() not in UNORDERED
    assert_frame_equal(
        found, pl.DataFrame(expected, strict=False), check_row_order=ordered, check_dtypes=False, rel_tol=1e-3
    )


@pytest.mark.parametrize(("frame", "definition", "expected"), COLUMN_CASES, ids=IDS[len(WHOLE) :])
def test_op_that_keeps_the_rows(frame: pl.LazyFrame, definition: dict, expected: dict) -> None:
    found = BaseOp.parse(definition).apply(frame, INPUTS, CONTEXT).collect()
    others = [name for name in frame.collect_schema().names() if name not in expected]
    assert_frame_equal(found.select(others), frame.select(others).collect())
    assert_frame_equal(found.select(*expected), pl.DataFrame(expected, strict=False), check_dtypes=False, rel_tol=1e-3)


@pytest.mark.parametrize(("frame", "definition", "expected"), ALL, ids=IDS)
def test_exported_code_gives_the_same_rows(frame: pl.LazyFrame, definition: dict, expected: dict) -> None:
    op = BaseOp.parse(definition)
    applied = op.apply(frame, INPUTS, CONTEXT).collect()
    exported = eval(f"lf.{op.export(CONTEXT)}", {"lf": frame, "pl": pl, "ds": ds, **INPUTS}).collect()
    assert_frame_equal(applied, exported, check_row_order=op.tag() not in UNORDERED)


@pytest.mark.parametrize(("frame", "definition", "expected"), ALL, ids=IDS)
def test_empty_tables_tell_the_columns(frame: pl.LazyFrame, definition: dict, expected: dict) -> None:
    op = BaseOp.parse(definition)
    empty = op.apply(frame.clear(), {port: other.clear() for port, other in INPUTS.items()}, CONTEXT).collect()
    if op.settled():
        assert empty.schema == op.apply(frame, INPUTS, CONTEXT).collect_schema()


def test_cast_and_explode() -> None:
    cast = BaseOp.parse({"cast": {"v": "Float64"}}).apply(LEFT, {}, CONTEXT)
    assert cast.collect_schema()["v"] == pl.Float64
    lists = pl.LazyFrame({"x": [[1, 2], [3]]})
    assert BaseOp.parse({"explode": ["x"]}).apply(lists, {}, CONTEXT).collect().height == 3


@pytest.mark.parametrize(
    "definition",
    [
        {"fill_null": {"columns": ["v"]}},
        {"cast": {"v": "Int65"}},
        {"cast": {"v": "__import__('os')"}},
        {"filter": "v", "drop": ["v"]},
        {"clip": {"columns": ["v"]}},
        {"bin": {"column": "v", "edges": [1], "equal": 3, "into": "b"}},
        {"bin": {"column": "v", "edges": [2, 1], "into": "b"}},
        {"bin": {"column": "v", "edges": [1], "labels": ["one"], "into": "b"}},
        {"extract": {"column": "k", "pattern": "(a)(b)", "into": ["a"]}},
        {"extract": {"column": "k", "pattern": "(a", "into": ["a"]}},
        {"sample": {"rows": 1, "fraction": 0.5}},
        {"fill_null": {"columns": ["v"], "value": 0, "by": ["k"]}},
        {"fill_null": {"columns": ["v"], "strategy": "zero", "by": ["k"]}},
        {"join": {"with": "r", "how": "full", "where": [{"column": "v", "is": "less", "to": "w"}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "less", "to": ""}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "between", "to": ["w", ""]}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "between", "to": "w"}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "less", "to": ["w", "t"]}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "within", "to": "w"}]}},
        {"join": {"with": "r", "where": [{"column": "v", "is": "less", "to": "w", "tolerance": 1}]}},
        {"resample": {"column": "t", "values": {}}},
        {"resample": {"column": "t", "values": {"t": {"aggregate": "count"}}}},
        {"url_parts": {"column": "k"}},
        {"from_list": {"column": "k", "take": "contains"}},
        {"from_list": {"column": "k", "take": "first", "value": 1}},
        {"window": {"add": {"r": {"function": "rank"}}}},
        {"window": {"add": {"r": {"function": "lag"}}}},
        {"window": {"add": {"r": {"function": "moving_sum", "column": "v"}}}},
        {},
    ],
)
def test_bad_definitions(definition: dict) -> None:
    with pytest.raises(ValidationError):
        BaseOp.parse(definition)


def test_every_op_has_a_case() -> None:
    assert {*IDS, "cast", "explode"} == set(BaseOp.registry)


MONTH = "DATE_TRUNC('month', at)"


@pytest.mark.parametrize(
    "definition",
    [
        {"filter": f"{MONTH} = '2026-12-01'"},
        {"with_columns": {"at": MONTH, "late": "start > '2026-06-01'", "text": r"REGEXP_LIKE('a b', '\bb')"}},
        {"group_by": {"by": ["start"], "agg": {"last": f"MAX({MONTH})", "late": "COUNT(*) FILTER (WHERE at > '2026-06-01')"}}},  # noqa: E501
        {"case": {"into": "x", "when": [{"if": f"{MONTH} > '2026-06-01'", "then": {"expr": MONTH}}]}},
        {"across": {"columns": ["at", "start"], "expression": "DATE_TRUNC('month', {column})", "name": "{column}_m"}},
        {"map_values": {"column": "start", "to": {"2026-01-01": "new"}, "otherwise": {"expr": f"STRFTIME({MONTH}, '%Y-%m')"}}},  # noqa: E501
        {"date_diff": {"from": "CAST('2026-10-01' AS DATE)", "to": MONTH, "unit": "working_day", "into": "days"}},
    ],
    ids=lambda definition: next(iter(definition)),
)  # fmt: skip
def test_an_expression_can_need_the_type_of_a_column(definition: dict) -> None:
    op = BaseOp.parse(definition)
    applied = op.apply(DAYS, {}, CONTEXT).collect()
    exported = eval(f"lf.{op.export(CONTEXT)}", {"lf": DAYS, "pl": pl, "ds": ds}).collect()
    assert_frame_equal(applied, exported, check_row_order=op.tag() not in UNORDERED)


def test_an_expression_for_many_columns_can_be_an_aggregate() -> None:
    share = {"columns": ["m"], "expression": "{column} / SUM({column})", "name": "{column}_share"}
    assert BaseOp.parse({"across": share}).apply(NUMBERS, {}, CONTEXT).collect()["m_share"].to_list() == [
        0.1,
        0.2,
        0.3,
        0.4,
    ]
    with pytest.raises(DefinitionError, match="the name of 2 columns"):
        ds.across(NUMBERS, ["n", "m"], "{column} * 2", name="twice")


def test_rows_that_an_op_leaves_out() -> None:
    kit = Kit(NUMBERS, INPUTS, CONTEXT)
    rest = BaseOp.parse({"filter": {"where": "n > 1", "rest": "small"}}).others(kit)["small"].collect()
    assert rest["n"].to_list() == [1, None]
    old = BaseOp.parse({"filter": {"where": f"{MONTH} = '2026-12-01'", "rest": "old"}})
    assert old.others(Kit(DAYS, {}, CONTEXT))["old"].collect()["at"].to_list() == [None]
    assert eval(repr(written(old)["old"]), {"lf": DAYS}).collect().height == 1
    join = {"with": "r", "on": ["k"], "unmatched": "lost", "unmatched_with": "idle"}
    others = BaseOp.parse({"join": join}).others(Kit(LEFT, INPUTS, CONTEXT))
    assert others["lost"].collect()["k"].to_list() == ["b"]
    assert others["idle"].collect()["k"].to_list() == ["c"]


def test_rows_without_a_match_under_more_conditions() -> None:
    join = {"with": "fees", "on": ["k"], "where": [{"column": "v", "is": "greater", "to": "low"}]}
    op = BaseOp.parse({"join": {**join, "unmatched": "lost", "unmatched_with": "idle"}})
    others = op.others(Kit(LEFT, INPUTS, CONTEXT))
    assert others["lost"].collect().rows() == [("b", None, 5)]
    # Both sides lose what has a missing value, and what only fits the key.
    assert others["idle"].collect()["fee"].to_list() == [2.0, 3.0]
    rows = {port: eval(repr(code), {"lf": LEFT, "ds": ds, **INPUTS}) for port, code in written(op).items()}
    assert_frame_equal(rows["lost"], others["lost"])
    assert_frame_equal(rows["idle"], others["idle"])


def written(op: BaseOp) -> dict:
    return op.others(Kit.written(op.ports(), CONTEXT))


def test_times_that_are_close() -> None:
    here = pl.LazyFrame({"at": [datetime(2026, 1, 1, 23), datetime(2026, 1, 2, 3)]})
    where = [{"column": "at", "is": "within", "to": "day", "tolerance": "2h"}]
    found = ds.join_where(here, pl.LazyFrame({"day": [date(2026, 1, 2)]}), where=where).collect()
    assert found["at"].to_list() == [datetime(2026, 1, 1, 23)]


def test_compared_tables_have_the_same_columns() -> None:
    other = pl.LazyFrame({"k": ["a"], "v": ["1"], "w": [1]})
    with pytest.raises(DefinitionError, match="v is Int64 here and String there, t is only here, w is only there"):
        ds.compare_rows(LEFT, other)


@pytest.mark.parametrize(
    ("column", "every", "message"),
    [
        ("k", "day", "k is String. Steps of time need a date or a time"),
        ("tt", "day", "Did you mean t"),
        ("day", "hour", "day holds dates, so a day is the smallest step"),
    ],
)
def test_what_has_no_regular_steps(column: str, every: str, message: str) -> None:
    frame = LEFT.with_columns(day=date(2026, 1, 1))
    op = BaseOp.parse({"resample": {"column": column, "every": every, "values": {"v": {"aggregate": "sum"}}}})
    with pytest.raises(DefinitionError, match=message):
        op.apply(frame, {}, CONTEXT)


def test_filled_columns_keep_their_type() -> None:
    frame = pl.LazyFrame({"n": [1, 4, None], "d": [date(2026, 1, 1), date(2026, 1, 4), None]})
    found = ds.fill_typical(frame, ["n", "d"], "median").collect()
    assert found.schema == frame.collect_schema()
    assert found.row(2) == (2, date(2026, 1, 2))


def test_a_sample_is_the_same_every_time() -> None:
    frame = pl.LazyFrame({"id": range(1_000), "g": ["a"] * 900 + ["b"] * 100})
    op = BaseOp.parse({"sample": {"fraction": 0.1, "by": ["g"], "seed": 4}})
    first, second = (op.apply(frame, {}, CONTEXT).collect() for _ in range(2))
    assert first.equals(second)
    assert first["id"].is_sorted()
    assert first["g"].value_counts(sort=True).to_dict(as_series=False) == {"g": ["a", "b"], "count": [90, 10]}


def test_a_pivot_refuses_too_many_columns() -> None:
    with pytest.raises(StepError, match="600 different values"):
        BaseOp.parse({"pivot": {"on": "id", "index": ["g"], "values": "g"}}).apply(
            pl.LazyFrame({"id": range(600), "g": "a"}), {}, CONTEXT
        )


def test_text_without_fields_cannot_be_unpacked() -> None:
    with pytest.raises(DefinitionError, match="is no struct"):
        BaseOp.parse({"unpack": {"column": "k"}}).apply(LEFT, {}, CONTEXT)


def test_new_settings_leave_the_fingerprints_of_older_flows_alone() -> None:
    definitions = [
        {"join": {"with": "r", "on": ["k"], "left_on": [], "right_on": [], "how": "left", "suffix": "_right"}},
        {"unique": {"by": ["k"], "keep": "first"}},
        {"fill_null": {"columns": ["v"], "value": 0, "strategy": None}},
        {"pivot": {"on": "k", "on_columns": ["a"], "index": ["t"], "values": "v", "aggregate": "first"}},
        {"filter": "v > 1"},
        {"date_diff": {"from": "a", "to": "b", "unit": "day", "into": "c"}},
    ]
    ops = [BaseOp.parse(item) for item in definitions]
    assert [op.model_dump(mode="json", by_alias=True, exclude=op.shared) for op in ops] == definitions


def test_areas_are_geojson_or_wkt_and_can_have_holes() -> None:
    ring = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
    geojson = json.dumps({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring, hole]}})
    wkt = "MULTIPOLYGON (((20 0, 30 0, 30 10, 20 0)), ((0 0, 1 0, 1 1, 0 0)))"
    places = pl.LazyFrame({"lat": [5.0, 5.0, 1.0, 0.5], "lon": [5.0, 2.0, 28.0, 0.7]})
    areas = pl.LazyFrame({"name": ["square", "pair"], "shape": [geojson, wkt]})
    found = ds.join_area(places, areas, at=["lat", "lon"], area="shape").collect()
    assert found.select("lon", "name").rows() == [
        (5.0, None),
        (2.0, "square"),
        (28.0, "pair"),
        (0.7, "square"),
        (0.7, "pair"),
    ]
    with pytest.raises(Exception, match="not a polygon"):
        ds.join_area(places, pl.LazyFrame({"shape": ["POINT (1 2)"]}), at=["lat", "lon"], area="shape").collect()
