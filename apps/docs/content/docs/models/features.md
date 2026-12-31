---
title: "Prepare features"
description: "Decide how each feature column becomes numbers for a model: missing values, categories, dates, texts, the scale, and which columns are kept."
---

A model learns from numbers. Every transform that trains a model, except `train_python`, turns each feature column into numbers by its type, so you can leave this page aside at first.
To do better, say for single columns what else should happen.

## What happens by itself

| Column type | Read as | Preparation |
| --- | --- | --- |
| Numbers and booleans | Number | A missing value becomes the median. |
| Strings, categoricals, and enums | Category | A column of zeros and ones for each value (one-hot). Values in fewer than 1% of the rows share a column, and a value that the model has never seen is treated like a rare one. A missing value is a value of its own. |
| Dates and datetimes | Date | The year, the month, the day, and the weekday, and for a datetime the hour. A missing part becomes the median. |

Some algorithms compare columns with each other, so a column with large numbers would drown the others: linear models, support vector machines, nearest neighbors, and neural networks. For the ones that the form offers, two things are different:

- Numbers are brought to the same scale.
- Of a date, the year stays a number. The month, the weekday, and the hour become [places on a circle](#take-parts-of-a-date).

A column of another type, such as a list, a time without a date, or a struct, causes an error that names the column. Turn it into a number or a text in a `query` transform, or exclude it.

The preparation is fitted with the estimator and stored inside the model, so scoring prepares rows in the same way. It learns only from the rows that the estimator learns from. The rows that [give the metrics](train.md#choose-how-the-model-is-validated) don't take part, not even in a median.

## Set up single columns

In `prepare`, name the columns that need something else. All others stay as they are.

```yaml title="flows/model.yaml"
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  estimator: lightgbm.LGBMClassifier
  prepare:
    income: {missing: mean, flag: true}
    country: {encode: target}
    zip_code: {kind: category, encode: frequency}
    signed_up: {parts: [year], cycles: [month, weekday]}
    last_message: {kind: text, words: 200}
```

In the Studio, open the transform and click **Set up every column**:

![The table with a line for each column of train_churn: whether it is used, how it is read, what a missing value becomes, what the model gets, and the scale. Three columns have settings of their own](../images/feature-table.png)

1. The table has a line for each column. To leave a column out, clear its checkbox.
2. Choose how a column is read, what a missing value becomes, and what the model gets. What is bold is set in the transform, and everything else happens by itself.
3. To undo the settings of a column, click the arrow at the end of its line.

With many columns, search for a name, or click **Changed** to see only the columns with settings of their own. The checkbox in the head of the table uses or leaves out every column that is shown.

## Fill missing values

| `missing` | A missing value becomes | For |
| --- | --- | --- |
| `median` | The median, which is the default | Numbers and dates |
| `mean` | The average | Numbers and dates |
| `most_frequent` | The most frequent value | Numbers, categories, and dates |
| `constant` | The value in `fill`, such as `{missing: constant, fill: 0}` | Numbers and categories |

For a date, the values are filled in for each part of it. Without `missing`, a category keeps the missing value as a value of its own.

That a value is missing can say something itself, such as an income that nobody wanted to tell. With `flag: true`, the model gets a column more, which says whether the value was missing. This works for numbers and dates.

:::note

A `fill_null` in a `query` transform before the training computes an average from all rows, also from the ones that measure the model. In `prepare`, it comes from the rows that the model learns from.

:::

## Encode a category

| `encode` | What the model gets | Use it |
| --- | --- | --- |
| `one_hot` | A column for each frequent value. This is the default | With up to some dozen values |
| `target` | The average of the target for the value, such as how many customers of a country leave | With many values, of which each has some rows |
| `frequency` | The share of the rows with the value | When it matters how common a value is |
| `ordinal` | A number for each value, in alphabetical order | With trees, to keep one column |
| `native` | The category as it is | With LightGBM, XGBoost, and CatBoost |

A number can stand for a category, too, such as a zip code or the number of a shop. Say so with `kind: category`.

With `target`, a row could see its own answer. So the rows are cut into five parts, and each part is encoded with what the other four say. A value that is new to the model gets the average of all rows.

`native` lets boosted trees divide the values into groups by themselves, which often works better than a column for each. With a `train` transform, the estimator must be from one of the three packages. In a `train_auto` transform, the other algorithms get the one-hot encoding. It doesn't go with `balance: smote`, because nothing lies between two categories.

## Take parts of a date

`parts` lists what becomes a number: `year`, `quarter`, `month`, `week`, `day`, `day_of_year`, `weekday`, `weekend`, `hour`, and `minute`. Weekdays count from Monday, 1.

As numbers, December and January are far apart. `cycles` puts a part on a circle, where they are neighbors: the model gets its sine and its cosine. All parts except `year` and `weekend` can be on a circle. That helps algorithms that compare columns. Trees do well with numbers.

If you give one of the two lists, only what you list is used. A datetime with a time zone gives the time that a clock in this zone shows.

A date itself says little about new rows when the model predicts the future: no row of next year has been seen yet. To use the time between two dates, compute it before the training, with [`date_diff`](../reference/ops.md#date_diff).

## Read a text

A comment or a message is a category that no other row has, so the usual encoding leaves nothing of it. If you read the column as `kind: text`, each of its most frequent words becomes a column. A word counts more when few other rows have it (TF-IDF). `words` limits how many, and the default is 100.

A text isn't read like that by itself, because the type of a column doesn't say whether it holds texts or names. If no value of a string column is in 1% of the rows, the training warns, and the page of the model shows the [warning](evaluate-and-score.md#read-the-warnings).

## Change the scale

| `scale` | What it does |
| --- | --- |
| `standard` | The average becomes 0, and the standard deviation 1. |
| `min_max` | The smallest value becomes 0, and the largest 1. |
| `robust` | Uses the median and the quartiles, which outliers hardly move. |
| `none` | Leaves the numbers as they are. |

Without `scale`, numbers become `standard` for the algorithms that need it, and stay as they are for the others. It also works for dates, and for categories with the encodings `target`, `frequency`, and `ordinal`. Trees don't care about the scale.

## Keep only the columns that matter

One-hot encoding, dates, and texts can make hundreds of columns, and most of them say little. `select` leaves such columns out before the estimator learns:

| `select` | What is kept |
| --- | --- |
| A number, such as `20` | So many of the best columns |
| `useful` | The columns that say more than chance |

Both look at the prepared columns, so a category with ten values counts as ten. Small forests rank them on the rows that the model learns from, separately in each fold. For `useful`, the forests see each column beside a shuffled copy of itself, which can't mean anything. A column stays when it matters more than 95% of all these copies.

The model still needs every feature to score rows, also those of which no column was kept. If a feature never helps, exclude it.

## Related pages

- See [Train a model](train.md) for the validation, the search, and everything else.
- See [Explain a model](explain.md) to find out which features matter.
- See the [transform reference](../reference/transforms.md#train) for every field of `prepare`.
