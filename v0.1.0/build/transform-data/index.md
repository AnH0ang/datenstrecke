Most transformations need no code. A `query` transform applies an ordered list of ops to a dataset. A `sql` transform runs one Polars SQL statement over one or more datasets. Both compile to a lazy Polars plan, so the engine reads only the columns and rows that the result needs.

## Build a query in the query builder

The query builder shows the ops of a `query` transform as a list, with the data after each one. The Studio calls an op a step.

1. On the canvas, click a `query` transform.
2. In the inspector, click **Open the query builder**.

[![The query builder of a query transform: its ops on the left, the form of the selected op, and a table of sample rows after that op](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/query-builder.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/query-builder.png>)

The left side lists the input `data` and the ops in order. The middle shows the form of the selected op. The table at the bottom shows a sample of the data.

### Add an op

1. Click **Add a step**.
2. Choose an op, such as **Filter rows** or **Join**.
3. Fill in the form of the op.

The table updates as you type. To compare the data before and after the selected op, click **Before** or **After step**.

To start an op from a column, click the button next to a column name in the table, and then choose an action such as **Filter rows**, **Rename**, **Change the type**, or **Group by it**.

### Reorder or remove an op

To move an op, click **Move up** or **Move down** on it. To remove an op, click **Remove the step**.

### Finish

To go back to the flow, click **Done**. Your ops are part of the unsaved edits of the flow, so [save them](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/edit-flows/index.md#save-your-edits>) next.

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

For the fields of each op, see the [op reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/ops/index.md>).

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

An expression can use the parameters of the project as `${params.NAME}` and the date of the run as `${run.date}`. See [Expressions](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/expressions/index.md>).

## Join another dataset

The ops of a `query` transform start from its input `data`. A `join`, `join_asof`, or `concat` op reads a second dataset. Name that dataset in the `inputs` of the transform, under a port that you choose, and refer to the port in the `with` field of the op:

flows/features.yaml

```yaml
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

When a transformation reads better as one statement, use a `sql` transform. Each port in its `inputs` is a table name in the statement:

flows/features.yaml

```yaml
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

To continue a `query` or `sql` transform in Python, export it. In the Studio, the **Code** tab of the inspector shows the transform as a Python function that you can paste into a `python` transform. On the command line, run the following command:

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

- See the [op reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/ops/index.md>) for the fields of every op.
- See [Write a Python transform](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/python-steps/index.md>) for transformations that need code.
- See [Check your data](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/checks/index.md>) to guard the dataset that a transform writes.
