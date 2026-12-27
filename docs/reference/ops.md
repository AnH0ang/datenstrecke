---
title: "Ops"
description: "Every op of a query transform with its fields: filter, with_columns, join, group_by, and 14 more."
---

An op is one operation of a `query` transform.
In YAML, an op is a mapping with one key, which names the op. The ops of a transform run in order: the first one works on the input `data`, and each one after it on the result of the one before.

```yaml
ops:
  - filter: amount > 0
  - with_columns: {net: amount / 1.19}
  - sort: net DESC
```

Fields that take an expression use Polars SQL. See [Expressions](expressions.md).

## Fields that every op has

Beside the key that names it, each op can have the following fields:

```yaml
ops:
  - filter: amount > 0
    comment: Refunds have a row of their own.
    group: clean up
  - drop_nulls: [customer_id]
    color: yellow
    group: clean up
  - limit: 1000
    enabled: false
```

| Field | Default | Description |
| --- | --- | --- |
| `enabled` | `true` | `false` leaves the op out, as if it weren't in the list. The check still reports an op that isn't written correctly. |
| `comment` | | What the op is for. The query builder and the exported code show it. |
| `color` | | Marks the op in the query builder: `yellow`, `blue`, `green`, or `pink`. |
| `group` | | A name. The query builder shows ops next to each other with the same group in one frame. |

Only `enabled` changes the result. Editing any of the others rebuilds nothing.

## Rows

### filter

Keeps the rows for which an expression is true.

```yaml
- filter: ts >= ${params.train_start} AND kind = 'purchase'
```

### sort

Orders the rows by one or more terms. A term is a column name, optionally followed by `ASC` or `DESC` and by `NULLS FIRST` or `NULLS LAST`.

```yaml
- sort: [plan, spend DESC NULLS LAST]
```

### limit

Keeps the first rows.

```yaml
- limit: 1000
```

### unique

Keeps one row per key.

```yaml
- unique: {by: [customer_id], keep: last}
```

| Field | Default | Description |
| --- | --- | --- |
| `by` | All columns | The key columns. |
| `keep` | `first` | Which row to keep: `first`, `last`, `any`, or `none`. With `none`, every row with a repeated key is removed. |

### drop_nulls

Removes the rows that have a null in one of the listed columns. An empty list tests every column.

```yaml
- drop_nulls: [customer_id, ts]
```

## Columns

### with_columns

Adds columns, or replaces columns of the same name. Each entry maps a column name to an expression.

```yaml
- with_columns:
    tenure_days: DATEDIFF('day', signup_date, ${run.date})
    spend: COALESCE(spend, 0)
```

All expressions of one op read the columns as they were before the op, so an expression can't use a column that the same op computes. Use a second `with_columns` op for that.

### select

Keeps the listed columns, in the listed order.

```yaml
- select: [customer_id, plan, spend]
```

### drop

Removes the listed columns.

```yaml
- drop: [email, signup_date]
```

### rename

Gives columns new names. Maps each old name to its new name.

```yaml
- rename: {ts: event_time}
```

### cast

Changes the type of columns. Maps each column to a Polars type, written the way Polars prints it.

```yaml
- cast:
    customer_id: Int64
    ts: Datetime(time_unit='us', time_zone='UTC')
    tags: List(String)
```

### fill_null

Replaces nulls in the listed columns by a value or by a strategy.

```yaml
- fill_null: {columns: [n_events, spend], value: 0}
```

| Field | Description |
| --- | --- |
| `columns` | Required. The columns to fill. |
| `value` | The value to fill with. |
| `strategy` | One of `forward`, `backward`, `min`, `max`, `mean`, `zero`, or `one`. |

Give either `value` or `strategy`.

### explode

Turns list columns into rows: one row per list item.

```yaml
- explode: [tags]
```

## Combine inputs

The ops of this section read a second table. Their `with` field names an input port of the transform, not a dataset, so the transform lists the dataset in its `inputs`:

```yaml
join_features:
  type: query
  inputs: {data: customers, activity: activity}
  outputs: {data: features}
  ops:
    - join: {with: activity, on: [customer_id], how: left}
```

The check reports a `with` that names no input of the transform.

### join

Adds the columns of another input.

```yaml
- join: {with: activity, on: [customer_id], how: left}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset to join. |
| `on` | | Key columns that have the same name on both sides. |
| `left_on`, `right_on` | | Key columns with different names, instead of `on`. |
| `how` | `inner` | One of `inner`, `left`, `right`, `full`, `semi`, `anti`, or `cross`. |
| `suffix` | `_right` | Added to a column of the other input whose name is already taken. |

The result keeps the order of the rows of the input `data`.

### join_asof

Joins each row to the nearest earlier or later row of another input, by a time or a number.

```yaml
- join_asof: {with: prices, on: ts, by: [product_id], strategy: backward, tolerance: 2d}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset to join. |
| `on` | | Required. The time or number column to match on. |
| `by` | | Columns that must be equal on both sides. |
| `strategy` | `backward` | `backward` takes the nearest earlier row, `forward` the nearest later one, and `nearest` whichever is closer. |
| `tolerance` | | The largest distance of a match, such as `2d` or `1h` for times, or a number. |

### concat

Appends the rows of other inputs.

```yaml
- concat: {with: [orders_2025, orders_2026], how: diagonal}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input ports of the datasets to append. |
| `how` | `vertical` | `vertical` needs the same columns on all sides. `diagonal` keeps all columns and fills the missing ones with null. The `_relaxed` variants, `vertical_relaxed` and `diagonal_relaxed`, also find a common type for columns that differ. |

## Reshape

### group_by

Gives one row per group.

```yaml
- group_by:
    by: [customer_id]
    agg:
      n_events: COUNT(*)
      n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
      last_seen: MAX(ts)
```

| Field | Description |
| --- | --- |
| `by` | The columns that form a group. An empty list gives one row for all rows. |
| `agg` | Required. Maps each new column to an aggregate expression. |

### pivot

Turns the values of a column into columns.

```yaml
- pivot:
    on: kind
    on_columns: [view, click, purchase]
    index: [customer_id]
    values: amount
    aggregate: sum
```

| Field | Default | Description |
| --- | --- | --- |
| `on` | | Required. The column whose values become columns. |
| `on_columns` | | Required. The values to turn into columns. They're listed, because the columns of a dataset must be known before the data is read. |
| `index` | | Required. The columns that identify a row of the result. |
| `values` | | Required. The column that fills the new columns. |
| `aggregate` | `first` | What to do with several values: `first`, `last`, `min`, `max`, `sum`, `mean`, `median`, or `len`. |

### unpivot

Turns columns into rows.

```yaml
- unpivot: {on: [q1, q2, q3, q4], index: [region], variable_name: quarter, value_name: revenue}
```

| Field | Default | Description |
| --- | --- | --- |
| `on` | | Required. The columns that become rows. |
| `index` | | The columns to keep as they are. |
| `variable_name` | `variable` | The name of the column that holds the former column names. |
| `value_name` | `value` | The name of the column that holds the values. |
