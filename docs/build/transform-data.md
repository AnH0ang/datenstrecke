---
title: "Transform data"
description: "Build a query transform op by op in the query builder, or write one SQL statement in a sql transform."
---

Most transformations need no code.
A `query` transform applies an ordered list of ops to a dataset. A `sql` transform runs one Polars SQL statement over one or more datasets.
Both compile to a lazy Polars plan, so the engine reads only the columns and rows that the result needs.

## Build a query in the query builder

The query builder shows the ops of a `query` transform as a list, with the data after each one. The Studio calls an op a step.

1. On the canvas, click a `query` transform.
1. In the inspector, click **Open the query builder**.

![The query builder of a query transform: its ops on the left, the form of the selected op, and a table of sample rows after that op](../images/query-builder.png)

The left side lists the input `data` and the ops in order. The middle shows the form of the selected op. The table at the bottom shows a [sample of the data](#look-at-the-data).

### Add an op

1. Click **Add a step**.
1. Choose an op, such as **Filter rows** or **Join**.
1. Fill in the form of the op.

The table updates as you type. To compare the data before and after the selected op, click **Before** or **After step**.

### Start an op from the data

- **From a value:** click a cell of the table, and then choose what happens to its value, such as **Keep rows with this value**, **Remove rows with this value**, or **Turn this value into null**. With the keyboard, move to a cell with the arrow keys and press <kbd>Enter</kbd>.
- **From a column:** click the button next to the name of the column, and then choose an action such as **Filter rows**, **Rename**, **Change the type**, or **Group by it**.
- **From a suggestion:** when the button next to a column name shows sparkles, its menu starts with actions that fit what the column holds, each with the reason. Examples are **Change to a number** for a text column that holds only numbers, **Remove outer spaces**, **Turn empty texts into null**, and **Leave out extreme values**.

The new op comes after the selected one. If the table shows the data **Before** the selected op, the new op comes before it.

Suggestions come from the same sample as the table. A value that isn't in the sample can still make the build fail, such as a text in a column that you change to a number.

### Disable an op

To see the data without an op, turn off the switch at the top of its form, or select the op and press <kbd>D</kbd>.
The op stays in the list, hatched, and the data goes through it unchanged. Builds skip it as well, and the check doesn't report an error in what it computes.

### Comment, color, and group ops

- To say what an op is for, write a comment at the top of its form. The comment shows on the op in the list, and in the [exported code](#export-a-transform-as-polars-code).
- To mark an op with a color, open its menu and choose one.
- To show ops together, open the menu of an op, click **Group…**, and enter a name. Ops next to each other with the same group share a frame, which you can collapse.

None of these changes the data, so none of them makes a build necessary.

### Reorder, duplicate, or remove an op

To move an op, drag it to its new place. If you drop it between two ops of a group, it joins the group.
With the keyboard, move the focus to the handle at the left edge of the op, press <kbd>Space</kbd>, move the op with the arrow keys, and press <kbd>Space</kbd> again.

The menu of an op has the other actions, such as **Duplicate**, **Move up**, **Move down**, and **Remove**. To open it, click the three dots on the op, or right-click the op.

To change several ops at once, click their numbers, or hold <kbd>Shift</kbd> and click the last one. Then open the menu of one of them.

### Copy ops to another transform

1. Select the ops, open their menu, and click **Copy**.
1. Open the query builder of the other transform.
1. Select the op after which the copies go, and click **Paste**.

If a copied op reads a second dataset, such as a **Join**, that dataset becomes an input of the other transform.
The clipboard holds the ops as YAML, so you can also paste them into a file.

### Keyboard shortcuts

These work while an op in the list has the focus. **Undo** and **Redo** work everywhere in the query builder.

| Shortcut | Action |
| --- | --- |
| <kbd>Cmd+C</kbd>, <kbd>Cmd+V</kbd> | Copy the selected ops, paste ops |
| <kbd>D</kbd> | Disable or enable |
| <kbd>Cmd+D</kbd> | Duplicate |
| <kbd>Cmd+G</kbd> | Group |
| <kbd>Delete</kbd> | Remove |
| <kbd>Cmd+Z</kbd>, <kbd>Cmd+Shift+Z</kbd> | Undo, redo |

On Windows and Linux, use <kbd>Ctrl</kbd> instead of <kbd>Cmd</kbd>.

### Finish

To go back to the flow, click **Done**. Your ops are part of the unsaved edits of the flow, so [save them](edit-flows.md#save-your-edits) next.

## Look at the data

The table in the query builder and in the SQL editor shows up to 1,000 rows. Nothing that you change here changes the data or your ops.

### Choose the sample

A preview doesn't compute the whole result. It reads a sample of each input, by default the first 100,000 rows. To read other rows, click **Sample**:

| Sample | Reads | Use it to |
| --- | --- | --- |
| **First rows** | The top of each input. The fastest choice. | Start with. |
| **Last rows** | The end of each input. | See the newest rows of a log. |
| **Random rows** | Rows from everywhere, the same ones each time. | Get a fair picture of data that is sorted. |
| **Whole keys** | All rows of some values of a column, in each input that has the column. | Check a join or an aggregate, which needs all rows of a key. |
| **Rows that fit** | Only the rows for which an [expression](#write-expressions) is true. | Look at rare rows. |

An input that doesn't have the column of the sample gives its first rows.
Every sample except **First rows** reads the whole input to find its rows, which takes longer for a large dataset. If an input hasn't been built, it's computed in full first.

Your browser keeps the sample for each transform. Other people, builds, and the canvas don't use it.

### Read the summaries

Above each column, a small chart shows how its values are spread, with the share of nulls and the number of distinct values. For a text column, the bars are its most frequent values.
The summaries count every row of the sample after the selected op, not only the rows in the table. To hide them, click **Summary**.

### Hide, reorder, and find

- To hide columns or to change their order, click **Columns**. Clear the checkbox of a column to hide it, and drag a column to move it.
- To see only the rows that contain a text, enter it in **Find in these rows**.
- To sort the rows, click the name of a column.

## The ops

The query builder offers 18 ops. Each one is an entry in the `ops` list of the transform.

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Filter rows** | `filter` | Keeps the rows for which an expression is true. |
| **Add columns** | `with_columns` | Computes new columns or replaces existing ones. |
| **Join** | `join` | Adds the columns of another input. |
| **Group and aggregate** | `group_by` | Gives one row per group. |
| **Keep columns** | `select` | Chooses columns and their order. |
| **Drop columns** | `drop` | Removes columns. |
| **Rename columns** | `rename` | Gives columns new names. |
| **Change types** | `cast` | Casts columns to other types. |
| **Sort** | `sort` | Orders the rows. |
| **Remove duplicates** | `unique` | Keeps one row per key. |
| **Drop rows with nulls** | `drop_nulls` | Removes rows that miss a value. |
| **Fill nulls** | `fill_null` | Replaces missing values. |
| **Limit rows** | `limit` | Keeps the first rows. |
| **Append rows** | `concat` | Adds the rows of other inputs. |
| **Join nearest** | `join_asof` | Joins the nearest earlier or later row. |
| **Pivot** | `pivot` | Turns the values of a column into columns. |
| **Unpivot** | `unpivot` | Turns columns into rows. |
| **Explode lists** | `explode` | Gives one row per list item. |

For the fields of each op, see the [op reference](../reference/ops.md).

## Write expressions

The `filter`, `with_columns`, and `group_by` ops take expressions in Polars SQL:

```yaml
ops:
  - filter: ts >= ${params.train_start} AND kind = 'purchase'
  - with_columns:
      tenure_days: DATEDIFF('day', signup_date, ${run.date})
      spend: COALESCE(spend, 0)
  - group_by:
      by: [customer_id]
      agg:
        n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
        spend: SUM(amount)
```

In the Studio, an expression completes the names of columns and functions as you type. To look up a function, click the function button at the right edge of the field. It lists the functions by what they're for, each with an example and its result. Click one to insert it.

An expression can use the parameters of the project as `${params.NAME}` and the date of the run as `${run.date}`. See [Expressions](../reference/expressions.md).

## Join another dataset

The ops of a `query` transform start from its input `data`.
A `join`, `join_asof`, or `concat` op reads a second dataset. Name that dataset in the `inputs` of the transform, under a port that you choose, and refer to the port in the `with` field of the op:

```yaml title="flows/features.yaml"
transforms:
  join_features:
    type: query
    inputs: {data: customers, activity: activity}
    outputs: {data: features}
    ops:
      - join: {with: activity, on: [customer_id], how: left}
      - drop: [email, signup_date, last_seen]
```

Here the port has the name of the dataset that it reads, but it doesn't have to. With `inputs: {data: customers, a: activity}`, the op reads `with: a`.

## Write a sql transform

When a transformation reads better as one statement, use a `sql` transform.
Each port in its `inputs` is a table name in the statement:

```yaml title="flows/features.yaml"
transforms:
  rate_by_plan:
    type: sql
    inputs: {f: features}
    outputs: {data: churn_by_plan}
    query: |
      SELECT plan, COUNT(*) AS customers, AVG(CAST(churned AS DOUBLE)) AS churn_rate
      FROM f
      GROUP BY plan
      ORDER BY churn_rate DESC
```

In the Studio, select the transform and click **Open the SQL editor** in the inspector.

## Export a transform as Polars code

To continue a `query` or `sql` transform in Python, export it.
In the Studio, the **Code** tab of the inspector shows the transform as a Python function that you can paste into a `python` transform.
On the command line, run the following command:

```bash
datenstrecke export summarize_activity
```

```python
import polars as pl


def summarize_activity(data: pl.LazyFrame) -> pl.LazyFrame:
    lf = data
    lf = lf.filter(pl.sql_expr("ts >= DATE '2026-01-01'"))
    lf = lf.group_by(['customer_id']).agg(
        pl.sql_expr('COUNT(*)').alias('n_events'),
        pl.sql_expr("COUNT(*) FILTER (WHERE kind = 'purchase')").alias('n_purchases'),
        pl.sql_expr('SUM(amount)').alias('spend'),
        pl.sql_expr('MAX(ts)').alias('last_seen'),
    )
    return lf
```

The arguments of the function are the input ports of the transform, so a `python` transform can run it with the same `inputs`.

## Related pages

- See the [op reference](../reference/ops.md) for the fields of every op.
- See [Write a Python transform](python-steps.md) for transformations that need code.
- See [Check your data](checks.md) to guard the dataset that a transform writes.
