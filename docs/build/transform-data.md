---
title: "Transform data"
description: "Build a query node step by step in the query builder, or write one SQL statement in a sql node."
---

Most transformations need no code.
A `query` node applies an ordered list of steps, called ops, to one input. A `sql` node runs one Polars SQL statement over one or more inputs.
Both compile to a lazy Polars plan, so the engine reads only the columns and rows that the result needs.

## Build a query in the query builder

The query builder shows a `query` node as a list of steps, with the data after each step.

1. On the canvas, click a `query` node.
1. In the inspector, click **Open the query builder**.

![The query builder for the features node: three steps on the left, the form of the Add columns step, and a table of sample rows after that step](../images/query-builder.png)

The left side lists the input and the steps in order. The middle shows the form of the selected step. The table at the bottom shows a sample of the data.

### Add a step

1. Click **Add a step**.
1. Choose a step, such as **Filter rows** or **Join**.
1. Fill in the form of the step.

The table updates as you type. To compare the data before and after the selected step, click **Before** or **After step**.

To start a step from a column, click the button next to a column name in the table, and then choose an action such as **Filter rows**, **Rename**, **Change the type**, or **Group by it**.

### Reorder or remove a step

To move a step, click **Move up** or **Move down** on it.
To remove a step, click **Remove the step**.

### Finish

To go back to the flow, click **Done**. Your steps are part of the unsaved edits of the flow, so [save them](edit-flows.md#save-your-edits) next.

## The steps

The query builder offers 18 steps. Each one is an op in the YAML of the node.

| Step in the Studio | Op | What it does |
| --- | --- | --- |
| **Filter rows** | `filter` | Keeps the rows for which an expression is true. |
| **Add columns** | `with_columns` | Computes new columns or replaces existing ones. |
| **Join** | `join` | Adds the columns of another node. |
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
| **Append rows** | `concat` | Adds the rows of other nodes. |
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

An expression can use the parameters of the project as `${params.NAME}` and the date of the run as `${run.date}`. See [Expressions](../reference/expressions.md).

## Write a sql node

When a transformation reads better as one statement, use a `sql` node.
Its `inputs` field gives each upstream node a table name:

```yaml
churn_by_plan:
  type: sql
  inputs: {f: features}
  query: |
    SELECT plan, COUNT(*) AS customers, AVG(CAST(churned AS DOUBLE)) AS churn_rate
    FROM f
    GROUP BY plan
    ORDER BY churn_rate DESC
```

In the Studio, select the node and click **Open the SQL editor** in the inspector.

## Export a node as Polars code

To continue a `query` or `sql` node in Python, export it.
The **Code** tab of the inspector shows the node as a Python function that you can paste into the `steps/` folder.
On the command line, run the following command:

```bash
datenstrecke export activity
```

```python
import polars as pl


def activity(events: pl.LazyFrame) -> pl.LazyFrame:
    lf = events
    lf = lf.filter(pl.sql_expr("ts >= DATE '2026-01-01'"))
    lf = lf.group_by(['customer_id']).agg(
        pl.sql_expr('COUNT(*)').alias('n_events'),
        pl.sql_expr('SUM(amount)').alias('spend'),
    )
    return lf
```

## Related pages

- See the [op reference](../reference/ops.md) for the fields of every op.
- See [Write a Python step](python-steps.md) for transformations that need code.
- See [Check your data](checks.md) to guard the output of a node.
