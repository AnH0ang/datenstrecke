---
title: "Expressions"
description: "The language of filters, computed columns, aggregates, and rules: Polars SQL with variables for parameters and the date of the run."
---

Several fields take an expression instead of a fixed value.
Expressions are written in the SQL dialect of Polars, and can use variables for the parameters of the project and the date of the run.

## Where expressions are used

| Field | Kind of expression |
| --- | --- |
| The `filter` op, and `if` in the `case` op | A condition for one row. |
| The values of the `with_columns` op, and `{expr: …}` in the `case` and `map_values` ops | A value for one row. |
| The `expression` of the `across` op | A value for one row, with `{column}` in the place of the column. |
| `from` and `to` in the `date_diff` op | A date or a time for one row. |
| The `agg` values of the `group_by` op | An aggregate over a group. |
| The `expr` check | A condition that must be true for every row. |
| The `query` of a `sql` transform | A whole statement. |
| The `query` of a dataset that is read from a database | A whole statement, which runs in the database. |

## Syntax

Column names are written as they are. Quote a name that isn't a plain identifier with double quotes.
Text values use single quotes.

```yaml
- filter: plan IN ('basic', 'pro') AND "signup date" IS NOT NULL
- with_columns:
    spend_per_event: spend / NULLIF(n_events, 0)
    segment: CASE WHEN spend > 100 THEN 'high' ELSE 'low' END
    tenure_days: DATEDIFF('day', signup_date, ${run.date})
- group_by:
    by: [plan]
    agg:
      customers: COUNT(*)
      purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
      churn_rate: AVG(CAST(churned AS DOUBLE))
```

In the Studio, the button at the right edge of an expression opens a list of the common functions with examples. For all functions and operators, see the [SQL reference of Polars](https://docs.pola.rs/api/python/stable/reference/sql/index.html).

## Variables

A variable is written as `${NAMESPACE.NAME}`:

| Variable | Value |
| --- | --- |
| `${params.NAME}` | The value of the parameter `NAME` for this build. See [Use parameters](../build/parameters.md). |
| `${run.date}` | The logical date of the run: today, or the date that the build was started with. |

In an expression, a variable becomes a typed literal. The type comes from the parameter, not from the text:

| Type of the value | Inserted as |
| --- | --- |
| `string` | `'text'`, with quotes inside the text escaped |
| `int`, `float` | `42`, `0.5` |
| `bool` | `TRUE`, `FALSE` |
| `date` | `DATE '2026-01-01'` |
| `datetime` | `CAST('2026-01-01 06:00:00' AS TIMESTAMP)` |

Because a value is always inserted as one literal, a value can never change the structure of an expression.

Don't put quotes around a variable. Write `ts >= ${params.train_start}`, not `ts >= '${params.train_start}'`.

The check reports a variable that doesn't exist and lists the parameters that the manifest defines.

## Relative dates

A condition such as "in the last 3 months" counts back from the date of the run, not from today. That way, a build for an earlier date gives the same rows again.

| Condition | Expression |
| --- | --- |
| In the last 3 months | `CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months' AND CAST(ts AS DATE) <= ${run.date}` |
| In this year | `DATEDIFF('year', ts, ${run.date}) = 0` |

- The unit is `day`, `week`, `month`, `quarter`, or `year`.
- The day of the run belongs to both. The first one is a span that ends with this day: on 26 December, the last 3 months start on 27 September. The second one is the whole calendar year, also the days after the run.
- `CAST(… AS DATE)` makes a time count with its whole day. A column that holds dates can do without it.

The Studio reads these expressions as the operators **is in the last** and **is in this**.

## Variables outside expressions

Variables also work in three places that aren't expressions:

- **Paths.** In the `path` of an external dataset, a variable is inserted as text: `exports/${run.date}/scores.parquet` becomes `exports/2026-12-26/scores.parquet`.
- **Fixed values of ops.** The values of `then` and `otherwise` in a [`case`](ops.md#case) op, and the `salt` of a [`hash`](ops.md#hash) op.
- **Arguments.** In the `params` of a `python`, `train`, or `train_python` transform, a value that consists of exactly one variable keeps the type of the variable. A variable inside longer text is inserted as text.

## Functions that aren't allowed

A build must give the same result each time that it runs with the same inputs. Functions whose result depends on the moment of the call break this, so the check rejects them:

- `NOW`
- `RANDOM`
- `CURRENT_DATE`
- `CURRENT_TIME`
- `CURRENT_TIMESTAMP`
- `LOCALTIMESTAMP`

Use `${run.date}` instead of the current date. To draw rows at random, use the [`sample`](ops.md#sample) op or a [`split`](transforms.md#split) transform. Both choose the same rows each time.

## Related pages

- See the [op reference](ops.md) for the ops that take expressions.
- See the [check reference](checks.md#expr) for the `expr` check.
