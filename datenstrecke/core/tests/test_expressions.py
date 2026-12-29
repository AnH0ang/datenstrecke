from datetime import date

import polars as pl
import pytest
from polars.exceptions import PolarsError

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.expressions import Context, literal, variables_in

FRAME = pl.LazyFrame(
    {
        "i": [1, 2, 3, 4],
        "f": [1.5, 2.5, None, 4.0],
        "s": ["Anna", "ben", None, "Cleo"],
        "b": [True, False, None, True],
        "d": [date(2026, 1, 1), date(2026, 2, 15), None, date(2025, 12, 31)],
        "g": ["x", "x", "y", "y"],
    }
)

# The expression table: every entry must compile and run on each supported Polars version.
EXPRESSIONS = [
    "i + 1", "i * 2 - 1", "f / 2", "i % 2", "-i", "ABS(-i)", "ROUND(f, 1)", "FLOOR(f)", "CEIL(f)", "SQRT(f)",
    "POWER(i, 2)", "LN(f)", "LOG10(f)", "EXP(f)", "SIGN(i)",
    "i > 1", "i >= 1 AND f < 3", "i = 1 OR i = 2", "NOT b", "i <> 2", "i BETWEEN 1 AND 3", "s IN ('Anna', 'ben')",
    "s NOT IN ('Anna')", "s IS NULL", "s IS NOT NULL", "f IS DISTINCT FROM 2.5",
    "CASE WHEN i > 2 THEN 'big' ELSE 'small' END", "CASE g WHEN 'x' THEN 1 WHEN 'y' THEN 2 END",
    "COALESCE(f, 0)", "NULLIF(i, 2)", "IFNULL(f, 1)", "GREATEST(i, 2)", "LEAST(i, 2)",
    "CAST(i AS DOUBLE)", "CAST(i AS VARCHAR)", "TRY_CAST(s AS INT)", "CAST(d AS TIMESTAMP)", "i::DOUBLE",
    "UPPER(s)", "LOWER(s)", "LENGTH(s)", "TRIM(s)", "LTRIM(s)", "RTRIM(s)", "SUBSTR(s, 1, 2)", "REPLACE(s, 'n', 'm')",
    "CONCAT(s, '-', g)", "s || g", "STARTS_WITH(s, 'A')", "ENDS_WITH(s, 'a')", "s LIKE 'A%'", "s ILIKE 'a%'",
    "REGEXP_LIKE(s, '^[A-Z]')", "LEFT(s, 2)", "RIGHT(s, 2)", "REVERSE(s)", "STRPOS(s, 'n')",
    "DATE '2026-02-01' > d", "EXTRACT(YEAR FROM d)", "DATE_PART('month', d)", "d + INTERVAL '1 day'",
    "DATEDIFF('day', d, DATE '2026-03-01')", "DATEDIFF('quarter', d, DATE '2026-03-01') = 0",
    "CAST(d AS DATE) > DATE '2026-03-01' - INTERVAL '3 months' AND CAST(d AS DATE) <= DATE '2026-03-01'",
    "DATE_TRUNC('month', d)", "STRFTIME(d, '%Y-%m')",
    "SUM(i) OVER (PARTITION BY g)", "ROW_NUMBER() OVER (PARTITION BY g ORDER BY i)",
    "SUM(i) OVER (PARTITION BY g ORDER BY i ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)",
    "LAG(i) OVER (PARTITION BY g ORDER BY i)", "RANK() OVER (ORDER BY i)",
]  # fmt: skip

AGGREGATES = [
    "COUNT(*)", "COUNT(f)", "COUNT(DISTINCT g)", "SUM(f)", "AVG(f)", "MIN(d)", "MAX(d)", "MEDIAN(f)", "STDDEV(f)",
    "VARIANCE(f)", "COUNT(*) FILTER (WHERE i > 1)", "SUM(f) FILTER (WHERE b)", "FIRST(s)", "LAST(s)",
    "QUANTILE_CONT(f, 0.9)", "AVG(CAST(b AS DOUBLE))",
]  # fmt: skip


@pytest.mark.parametrize("expression", EXPRESSIONS)
def test_expression_runs(expression: str) -> None:
    assert FRAME.sql(f"SELECT {expression} AS x FROM self").collect().height == 4


@pytest.mark.parametrize("expression", AGGREGATES)
def test_aggregate_runs(expression: str) -> None:
    assert FRAME.sql(f"SELECT g, {expression} AS x FROM self GROUP BY g").collect().height == 2


@pytest.fixture
def context() -> Context:
    return Context(run_date=date(2026, 12, 26), params={"start": date(2026, 1, 1), "name": "O'Neil", "n": 3})


def test_variable_becomes_a_typed_literal(context: Context) -> None:
    assert context.render("d >= ${params.start}") == "d >= DATE '2026-01-01'"
    assert context.render("s = ${ params.name }") == "s = 'O''Neil'"
    assert context.text("out/${run.date}.csv") == "out/2026-12-26.csv"


def test_variable_keeps_its_type_as_a_parameter(context: Context) -> None:
    found = context.resolve({"since": "${params.start}", "edges": [1, "${params.n}"], "label": "v${params.n}"})
    assert found == {"since": date(2026, 1, 1), "edges": [1, 3], "label": "v3"}


@pytest.mark.parametrize("expression", ["NOW()", "d < CURRENT_DATE", "random()", "current_timestamp"])
def test_impure_functions_are_refused(context: Context, expression: str) -> None:
    with pytest.raises(DefinitionError, match="not allowed"):
        context.render(expression)


def test_an_empty_expression_says_so(context: Context) -> None:
    with pytest.raises(DefinitionError, match="The expression is empty"):
        context.render(" ")


def test_impure_words_inside_text_are_fine(context: Context) -> None:
    assert context.render("s = 'NOW()'") == "s = 'NOW()'"


def test_unknown_variables_are_refused(context: Context) -> None:
    with pytest.raises(DefinitionError, match="Unknown parameter nope"):
        context.render("${params.nope}")
    with pytest.raises(DefinitionError, match="Unknown variable"):
        context.render("${env.home}")


def test_variables_in_finds_nested_mentions() -> None:
    assert variables_in({"a": ["${params.x}"], "b": {"c": "${run.date} ${params.y}"}}) == {
        "params.x", "params.y", "run.date",
    }  # fmt: skip


def test_literal_of_a_boolean() -> None:
    assert literal(True) == "TRUE"


def test_a_date_does_not_compare_with_text() -> None:
    with pytest.raises(PolarsError):
        FRAME.sql("SELECT * FROM self WHERE d > '2026-01-01x'").collect()
