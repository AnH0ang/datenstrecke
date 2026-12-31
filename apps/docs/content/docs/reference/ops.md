---
title: "Ops"
description: "Every op of a query transform with its fields: filter, case, window, join, group_by, and 45 more."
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
| `enabled` | `true` | `false` leaves the op out, as if it weren't in the list. An output for the rows that it leaves out is then empty. The check still reports an op that isn't written correctly. |
| `comment` | | What the op is for. The query builder and the exported code show it. |
| `color` | | Marks the op in the query builder: `yellow`, `blue`, `green`, or `pink`. |
| `group` | | A name. The query builder shows ops next to each other with the same group in one frame. |

Only `enabled` changes the result. Editing any of the others rebuilds nothing.

## Choose columns by a rule

A field for several columns takes a list of names. In the ops that are marked with **Columns or a rule** below, it also takes a rule, which finds the columns by their type or their name. A rule also reaches columns that are added later:

```yaml
- round: {columns: {type: number, except: [customer_id]}, decimals: 2}
- drop: {name: ^tmp_}
```

| Field | Description |
| --- | --- |
| `type` | `number`, `text`, `time` (dates and times), or `boolean`. |
| `name` | A regular expression that is found in the name. |
| `except` | Columns to leave out all the same. |

A column must meet both `type` and `name` when both are given. A rule with only `except` takes all other columns.

## Change or add columns

Ops that change columns write the result into the same column. Most of them take a `suffix`, which keeps the column and adds a new one: `suffix: _clean` puts the result of `name` into `name_clean`.

## Rows

### filter

Keeps the rows for which an expression is true.

```yaml
- filter: ts >= ${params.train_start} AND kind = 'purchase'
```

To compare a date with the date of the run, use an interval: `CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months'`. See [Relative dates](expressions.md#relative-dates).

To keep the other rows too, give a mapping. The field `rest` names an output of the transform, which gets every row for which the condition is false or can't be told, because a value is missing:

```yaml
clean_orders:
  type: query
  inputs: {data: orders}
  outputs: {data: orders_valid, rejected: orders_rejected}
  ops:
    - filter: {where: amount > 0, rest: rejected}
```

| Field | Description |
| --- | --- |
| `where` | Required. The condition. |
| `rest` | Required. The output port for the other rows. Give it a dataset in the `outputs` of the transform. |

The other rows leave at this point. The ops after it don't change them.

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

### top

Keeps the first rows of each group.

```yaml
- top: {rows: 3, by: [customer_id], order: [amount DESC]}
```

| Field | Default | Description |
| --- | --- | --- |
| `rows` | | Required. How many rows of each group to keep. |
| `order` | | Required. What comes first, as terms like the ones of [`sort`](#sort). |
| `by` | | The columns that form a group. Without it, all rows are one group. |

### sample

Keeps some rows, chosen at random. Every build chooses the same ones, as long as the input has the same rows in the same order.

```yaml
- sample: {fraction: 0.1, by: [plan], seed: 7}
```

| Field | Default | Description |
| --- | --- | --- |
| `rows` | | How many rows to keep. With `by`, as many of each group. |
| `fraction` | | In the place of `rows`: the share to keep, above 0 and up to 1. |
| `by` | | Takes the sample from each group of these columns, so that a small group keeps its share. |
| `seed` | `0` | Another number gives another sample. |

Give either `rows` or `fraction`. To divide rows into several parts, use a [`split`](transforms.md#split) transform.

### unique

Keeps one row per key.

```yaml
- unique: {by: [customer_id], keep: last, count: copies}
```

| Field | Default | Description |
| --- | --- | --- |
| `by` | All columns | The key columns. |
| `keep` | `first` | Which row to keep: `first`, `last`, `any`, or `none`. With `none`, every row with a repeated key is removed. |
| `count` | | A new column with the number of rows that had the key. |

### drop_nulls

Removes the rows that have a null in one of the listed columns. An empty list tests every column. Takes **columns or a rule**.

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

### case

Gives each row the value of the first condition that is true.

```yaml
- case:
    into: segment
    when:
      - {if: spend > 100, then: high}
      - {if: spend > 10, then: {expr: "UPPER(plan)"}}
    otherwise: low
```

| Field | Description |
| --- | --- |
| `into` | Required. The column that gets the value. |
| `when` | Required. Conditions in `if` with their values in `then`, tried in order. |
| `otherwise` | The value of all other rows. Without it, they get null. |

A value is fixed, or an expression in `{expr: …}`. A fixed value can be a variable, such as `${params.limit}`.

### map_values

Replaces the values of a column by a list of new ones.

```yaml
- map_values: {column: channel, to: {A: app, W: website}, otherwise: other, into: sent_by}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the old values. |
| `to` | | Required. Maps each old value to its new one. Old values are compared as text, so `1` is also the number 1. |
| `otherwise` | They stay | The new value of all others: a fixed one, or an expression in `{expr: …}`. To clear them, use `{expr: "NULL"}`. |
| `into` | `column` | A new column for the result. |

### window

Computes from other rows of the group, and keeps every row.

```yaml
- window:
    by: [customer_id]
    order: [ts]
    add:
      purchase: {function: row_number}
      previous_amount: {function: lag, column: amount}
      amount_7: {function: moving_mean, column: amount, rows: 7}
```

| Field | Default | Description |
| --- | --- | --- |
| `by` | | The columns that form a group. Without it, all rows are one group. |
| `order` | As they are | What is earlier and later, as terms like the ones of [`sort`](#sort). The rows of the result keep their place. |
| `add` | | Required. Maps each new column to its `function`, with `column` and `rows` where the function needs them. |

| Function | Result |
| --- | --- |
| `row_number` | The number of the row, from 1. |
| `rank`, `dense_rank` | The rank by `order`. Equal rows get the same one. After them, `rank` leaves a gap and `dense_rank` doesn't. |
| `lag`, `lead` | The value of `column`, `rows` rows earlier or later. Without `rows`, the next one. |
| `difference` | The value minus the one `rows` rows earlier. |
| `running_sum`, `running_mean`, `running_min`, `running_max` | Over all rows so far. |
| `moving_sum`, `moving_mean`, `moving_min`, `moving_max` | Over the last `rows` rows, with this one. |
| `sum`, `mean`, `min`, `max` | Over the whole group. |
| `count` | The number of rows in the group. |
| `share` | The value divided by the sum of the group. |

### across

Computes the same expression for many columns. Takes **columns or a rule**.

```yaml
- across: {columns: {name: ^rating_}, expression: "COALESCE({column}, 3)", name: "{column}_known"}
```

| Field | Default | Description |
| --- | --- | --- |
| `columns` | | Required. The columns to compute it for. |
| `expression` | | Required. An expression in which `{column}` stands for the column. |
| `name` | `{column}` | The name of each result. `{column}` alone replaces the column. |

### select

Keeps the listed columns, in the listed order. Takes **columns or a rule**.

```yaml
- select: [customer_id, plan, spend]
```

### drop

Removes the listed columns. Takes **columns or a rule**.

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

Replaces nulls in the listed columns by a value or by a strategy. Takes **columns or a rule**, and a `suffix`.

```yaml
- fill_null: {columns: [n_events, spend], value: 0}
```

| Field | Description |
| --- | --- |
| `columns` | Required. The columns to fill. |
| `value` | The value to fill with. |
| `strategy` | One of `forward`, `backward`, `min`, `max`, `mean`, `median`, `mode` (the most frequent value), `zero`, or `one`. |
| `by` | Columns that form a group. The value then comes from the rows of the same group. Not with `value`, `zero`, or `one`. |

Give either `value` or `strategy`. In a group without any value, the nulls stay.

```yaml
- fill_null: {columns: [temperature], strategy: forward, by: [district]}
- fill_null: {columns: [age], strategy: median, by: [plan], suffix: _known}
```

`forward` and `backward` take the value of the row before or after, so [sort](#sort) the rows first.
A column keeps its type, so the mean and the median of whole numbers lose their fraction. If several values are equally frequent, `mode` takes the smallest one.

### unpack

Turns the fields of JSON objects into columns.

```yaml
- unpack: {column: details, fields: {app.version: String, photos: Int64}, prefix: sent_}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. A text column that holds JSON objects, or a struct. |
| `fields` | All fields of a struct | Maps each field to a Polars type. Text needs it, because the columns must be known before the data is read. A dot leads into an object: `app.version` becomes the column `app_version`. |
| `prefix` | | How the names of the new columns start. |

A field that is missing, or that doesn't fit its type, becomes null.

### explode

Turns list columns into rows: one row per list item.

```yaml
- explode: [tags]
```

### from_list

Takes something from each list of a list column, or sorts the lists.

```yaml
- from_list: {column: tags, take: length, into: n_tags}
- from_list: {column: tags, take: contains, value: sale, into: on_sale}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the lists. To make a list from a text, use `STRING_TO_ARRAY` in [`with_columns`](#with_columns). |
| `take` | | Required. `length`, `text` (all items as one text), `first`, `last`, `contains` (true or false), or `sorted`. |
| `separator` | `", "` | For `text`: what stands between the items. |
| `value` | | For `contains`, where it's required: the item to look for. |
| `descending` | `false` | For `sorted`: the largest item comes first. |
| `into` | `column` | A new column for the result. |

An empty list has the length 0, and no first item. To get one row per item, use [`explode`](#explode).

## Numbers

### round

Rounds numbers. Halves are rounded away from zero. Takes **columns or a rule**, and a `suffix`.

```yaml
- round: {columns: [amount], decimals: 2}
```

### clip

Keeps numbers within bounds: what is smaller becomes `min`, and what is larger becomes `max`. Takes **columns or a rule**, and a `suffix`.

```yaml
- clip: {columns: [age], min: 0, max: 100}
```

### bin

Sorts numbers into a few ranges.

```yaml
- bin: {column: age, edges: [18, 65], labels: [child, adult, senior], into: age_group}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the numbers. |
| `edges` | | Where one bin ends and the next one starts. A value on an edge belongs to the upper bin. |
| `equal` | | A number of bins that are equally wide. |
| `quantiles` | | A number of bins with equally many rows, such as 4 for quartiles. |
| `labels` | | A name for each bin, from the lowest one on. Without it, bins between edges are called `under 18`, `18 to 65`, and `65 and over`, and other bins are numbered from 1. |
| `into` | | Required. The column that gets the name of the bin. |

Give one of `edges`, `equal`, or `quantiles`.

### scale

Brings numbers to a common scale. Takes **columns or a rule**, and a `suffix`.

```yaml
- scale: {columns: [spend, n_events], method: min_max, suffix: _scaled}
```

| Method | Result |
| --- | --- |
| `standard` | Mean 0 and standard deviation 1. This is the default. |
| `min_max` | Between 0 and 1. |
| `robust` | By the median and the quartiles, which outliers hardly move. |

The numbers come from all rows of the table. For the features of a model, that includes the rows it is tested on, so scale them in the model instead. A `train` transform does that by itself.

### outliers

Finds values that are far away from the others. Takes **columns or a rule**.

```yaml
- outliers: {columns: [amount], method: iqr, factor: 1.5, action: clip, by: [plan]}
```

| Field | Default | Description |
| --- | --- | --- |
| `columns` | | Required. The columns to look at. |
| `method` | `iqr` | `iqr` measures from the quartiles, in distances between them. `deviation` measures from the mean, in standard deviations. |
| `factor` | `1.5` | How far a value may be away. For `deviation`, 3 is usual. |
| `action` | `mark` | `mark` adds a column `NAME_outlier` with true or false. `drop` removes the row. `clip` sets the value to the bound. `null` clears it. |
| `by` | | Compares each value only with its own group. |

## Text

### clean_text

Trims texts and changes their case. Takes **columns or a rule**, and a `suffix`.

```yaml
- clean_text: {columns: {type: text}, single_spaces: true, case: lower, empty: "null"}
```

| Field | Default | Description |
| --- | --- | --- |
| `trim` | `true` | Removes blanks at the start and the end. |
| `single_spaces` | `false` | Turns several blanks in a row into one. |
| `accents` | `keep` | `remove` turns é into e. |
| `case` | `keep` | `lower`, `upper`, or `title`. |
| `empty` | `keep` | `"null"` turns an empty text into null. Write it in quotes, because a plain `null` is no text in YAML. |

### replace

Finds a text and puts another one in its place. Takes **columns or a rule**, and a `suffix`.

```yaml
- replace: {columns: [message], find: "pls", to: please, ignore_case: true}
```

| Field | Default | Description |
| --- | --- | --- |
| `find` | | Required. The text to find. |
| `to` | | What comes in its place. Without it, the text is removed. |
| `match` | `part` | `part` finds it anywhere, `whole` only as a whole value, and `pattern` as a regular expression. In a pattern, `$1` in `to` stands for what the first pair of brackets found. |
| `ignore_case` | `false` | Capital and small letters are the same. |

### split_column

Divides a text into columns.

```yaml
- split_column: {column: name, by: " ", into: [first_name, last_name]}
```

Every name in `into` gets one part. The last one gets everything that is left, and a part that is missing is null.

### extract

Takes the part of a text that fits a pattern.

```yaml
- extract: {column: message, pattern: '^Bike (\d+): (.*)$', into: [bike_id, trouble]}
```

| Field | Description |
| --- | --- |
| `column` | Required. The column with the text. |
| `pattern` | Required. A [regular expression](https://docs.rs/regex/latest/regex/#syntax). |
| `into` | Required. A new column for each pair of brackets in the pattern. |

A text that doesn't fit gives null.

### url_parts

Takes the parts of a web address, each as a new column.

```yaml
- url_parts: {column: page, parts: [host, path], params: [utm_source]}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the addresses. |
| `parts` | | Any of `scheme`, `host`, `port`, `path`, `query` (everything behind the question mark), and `fragment` (everything behind the `#`). |
| `params` | | Parameters behind the question mark. A new column for each, with signs such as `%20` decoded. |
| `prefix` | The old name and `_` | How the new names start. `""` gives the names of the parts and parameters. |

Give at least one part or one parameter. A part that is missing gives null, and a parameter without a value an empty text. The `https://` at the start can be missing too.

### email_parts

Divides an e-mail address into its name and its domain.

```yaml
- email_parts: {column: email}
```

This adds the columns `email_name` and `email_domain`. For `ada@Example.com`, they hold `ada` and `example.com`. What is no e-mail address gives null.

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the addresses. |
| `prefix` | The old name and `_` | How the new names start. `""` gives `name` and `domain`. |

### hash

Replaces values by their SHA-256 hash. Equal values stay equal, so you can still join and count them. Takes **columns or a rule**, and a `suffix`.

```yaml
- hash: {columns: [email], salt: "${params.salt}"}
```

The hash is the one of `salt` followed by the value. Without a salt, anybody can hash a known address and look for it. The salt stands in the project, so it's no secret for people who can read the project.

### mask

Hides the characters of a text. Takes **columns or a rule**, and a `suffix`.

```yaml
- mask: {columns: [phone], first: 3, last: 2, character: x}
```

| Field | Default | Description |
| --- | --- | --- |
| `first`, `last` | `0` | How many characters stay readable at the start and at the end. |
| `character` | `*` | What hides a character. |

A text that is no longer than what would stay readable is hidden as a whole.

## Dates and places

### parse_dates

Reads dates and times that are written as text. Takes **columns or a rule**, and a `suffix`.

```yaml
- parse_dates: {columns: [received], formats: ["%d.%m.%Y %H:%M", "%Y-%m-%dT%H:%M"], to: datetime}
```

| Field | Default | Description |
| --- | --- | --- |
| `formats` | | Required. [Formats](https://docs.rs/chrono/latest/chrono/format/strftime/index.html), tried in order. |
| `to` | `date` | `date`, `datetime`, or `time`. |

A text that fits no format becomes null. To notice that, give the dataset a [`not_null`](checks.md#not_null) check, or send these rows to an output of their own with [`filter`](#filter).

### date_parts

Takes parts of a date or a time, each as a new column.

```yaml
- date_parts: {column: ts, parts: [year, month, weekday, weekend]}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the date or the time. |
| `parts` | | Required. Any of `date`, `year`, `quarter`, `month`, `week`, `day`, `weekday` (1 is Monday), `weekend` (true or false), `day_of_year`, `hour`, `minute`, and `second`. |
| `prefix` | The old name and `_` | How the new names start. `""` gives the names of the parts. |

### date_diff

Counts the days, or other units, from one time to another.

```yaml
- date_diff: {from: signup_date, to: "${run.date}", unit: day, into: tenure_days}
```

| Field | Default | Description |
| --- | --- | --- |
| `from`, `to` | | Required. A column, or any other expression that gives a date or a time. |
| `unit` | `day` | `second`, `minute`, `hour`, `day`, `working_day`, `week`, `month`, `quarter`, or `year`. |
| `into` | | Required. The column that gets the number. |

Months, quarters, and years are counted by the calendar: from 31 January to 1 March are 2 months.

A `working_day` is a day from Monday to Friday. Holidays count as well, because they differ by country. The first day counts and the last one doesn't, so from Friday to Monday is 1 working day.

### date_shift

Moves a date forward or back.

```yaml
- date_shift: {column: ordered_on, by: 2, unit: working_day, into: deliver_by}
- date_shift: {column: signup_date, by: trial_months, unit: month, into: trial_ends}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The column with the date or the time. |
| `by` | | Required. How far: a whole number, or a column that holds one. A negative one goes back. |
| `unit` | `day` | `day`, `working_day`, `week`, `month`, `quarter`, or `year`. |
| `into` | `column` | A new column for the result. |

A `working_day` is a day from Monday to Friday, as for [`date_diff`](#date_diff). One working day after a Saturday is Monday.
A month that is too short gives its last day: one month after 31 January is 28 or 29 February. A time of day stays the same.

### distance

Measures the distance of two places in a straight line over the ground.

```yaml
- distance: {from: [lat, lon], to: [52.5208, 13.4094], unit: km, into: to_centre}
```

| Field | Default | Description |
| --- | --- | --- |
| `from`, `to` | | Required. Latitude and longitude in degrees, each as a column or as a number. |
| `unit` | `km` | `km`, `m`, or `mi`. |
| `into` | `distance` | The column that gets the distance. |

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
| `where` | | More conditions for a match. See [Join on other conditions](#join-on-other-conditions). |
| `how` | `inner` | One of `inner`, `left`, `right`, `full`, `semi`, `anti`, or `cross`. |
| `suffix` | `_right` | Added to a column of the other input whose name is already taken. |
| `unmatched` | | An output port that gets the rows from here that have no match. |
| `unmatched_with` | | An output port that gets the rows of the other input that have no match. |

The result keeps the order of the rows of the input `data`.

Rows without a match are often a mistake in the data. To see them, send them to datasets of their own:

```yaml
add_customers:
  type: query
  inputs: {data: orders, customers: customers}
  outputs: {data: orders_full, lost: orders_without_customer, idle: customers_without_order}
  ops:
    - join: {with: customers, on: [customer_id], how: inner, unmatched: lost, unmatched_with: idle}
```

#### Join on other conditions

With `where`, two rows match only when their keys are equal and every condition is true. This finds the price that was valid on the day of an order:

```yaml
- join:
    with: prices
    on: [product_id]
    where:
      - {column: ordered_on, is: between, to: [valid_from, valid_until]}
    how: left
```

Each condition compares a column here with one or two columns of the other input:

| Field | Description |
| --- | --- |
| `column` | Required. The column here. |
| `is` | Required. `less`, `at_most`, `greater`, `at_least`, `between`, or `within`. |
| `to` | Required. The column of the other input. For `between`, a list of two: the lowest value and the highest one. Both ends count. |
| `tolerance` | For `within`, where it's required: how far apart the two may be, such as `2d` or `1h` for times, or a number. |

- A row can have several matches, and then it's there once for each. For only the nearest one in time, use [`join_asof`](#join_asof).
- A missing value never meets a condition. If a price that is still valid has no `valid_until`, fill it first.
- `where` works with `inner`, `left`, `semi`, and `anti`, and with both outputs for rows without a match. It doesn't work with `right`, `full`, and `cross`. To see the rows of the other input without a match, use `unmatched_with`.
- Without keys, every row is compared with every other one, which can take long for large tables.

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

### join_fuzzy

Joins texts that are written alike, such as names with typing errors.

```yaml
- join_fuzzy: {with: stations, on: place, to: name, by: [district], threshold: 0.5}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset to join. |
| `on`, `to` | | Required. The text column here, and the one there. |
| `by` | | Columns that must be equal on both sides. It also makes the join much faster. |
| `threshold` | `0.5` | The least similarity of a match, from 0 to 1. |
| `keep` | `best` | `best` takes the most similar text, and `all` every one above the threshold. |
| `how` | `left` | `left` also keeps rows without a match, and `inner` leaves them out. |
| `into` | `similarity` | The column that gets the similarity. |
| `suffix` | `_right` | Added to a column of the other input whose name is already taken. |

Each text is cut into pieces of three letters. The similarity is the share of the pieces that both texts have. Capitals, accents, punctuation, and the order of the words don't count. `Opra` and `Opera` have a similarity of 0.55, `Centrl Station` and `Central Station` one of 0.84.

### join_near

Joins places that are close to each other.

```yaml
- join_near: {with: stations, at: [lat, lon], to: [lat, lon], within: 2, unit: km}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset to join. |
| `at`, `to` | | Required. The columns of latitude and longitude, in degrees, here and there. |
| `within` | | The largest distance. Without it, every row is compared with every other one, so give it for large tables. |
| `unit` | `km` | `km`, `m`, or `mi`. |
| `keep` | `nearest` | Only the nearest place, or `all` within the distance. |
| `how` | `left` | `left` also keeps rows without a match, and `inner` leaves them out. |
| `into` | `distance` | The column that gets the distance. |
| `suffix` | `_right` | Added to a column of the other input whose name is already taken. |

### join_area

Joins each place to the areas that it lies in, such as districts or delivery zones.

```yaml
- join_area: {with: zones, at: [lat, lon], area: shape}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset with the areas. |
| `at` | | Required. The columns of latitude and longitude here, in degrees. |
| `area` | | Required. The column there that holds polygons or multipolygons as text, in GeoJSON or WKT. Both give the longitude first. Holes count as outside. |
| `how` | `left` | `left` also keeps places without an area, and `inner` leaves them out. |
| `suffix` | `_right` | Added to a column of the other input whose name is already taken. |

A place that lies in several areas gives a row for each. The edges are straight lines between the coordinates, so an area can't cross the 180th meridian.

### concat

Appends the rows of other inputs.

```yaml
- concat: {with: [orders_2025, orders_2026], how: diagonal}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input ports of the datasets to append. |
| `how` | `vertical` | `vertical` needs the same columns on all sides. `diagonal` keeps all columns and fills the missing ones with null. The `_relaxed` variants, `vertical_relaxed` and `diagonal_relaxed`, also find a common type for columns that differ. |

### compare_rows

Keeps the rows that another input has too, or the ones that it lacks. In SQL, these are `INTERSECT` and `EXCEPT`.

```yaml
- compare_rows: {with: customers_last_month, keep: only_here}
```

| Field | Default | Description |
| --- | --- | --- |
| `with` | | Required. The input port of the dataset to compare with. |
| `keep` | `both` | `both` keeps the rows that are in both tables, and `only_here` the ones that aren't in the other table. |

Whole rows are compared, and two missing values are equal. Both tables need the same columns with the same types, in any order. A row that is there several times stays as often, so to keep it once, add [`unique`](#unique).
To compare only by a key, use a [`join`](#join) with `semi` or `anti`.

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
    aggregate: [sum, mean]
```

| Field | Default | Description |
| --- | --- | --- |
| `on` | | Required. The column whose values become columns. |
| `on_columns` | Found in the data | The values to turn into columns. See below. |
| `index` | | Required. The columns that identify a row of the result. |
| `values` | | Required. The column that fills the new columns, or a list of them. |
| `aggregate` | `first` | What to do with several values: `first`, `last`, `min`, `max`, `sum`, `mean`, `median`, or `len`. A list gives a set of columns for each. |

The new columns have the names of the values, such as `purchase`. With a list in `values`, the name of the column stands in front: `amount_purchase`. With a list in `aggregate`, the aggregate stands behind: `purchase_sum`.

Without `on_columns`, each build finds the values in the data, at most 500 of them. The columns of the dataset are then known only after its first build. Until then, the check can't look at the ops and the transforms that come after the pivot. List the values when something relies on the columns.

### unpivot

Turns columns into rows.

```yaml
- unpivot: {on: [q1, q2, q3, q4], index: [region], variable_name: quarter, value_name: revenue}
```

| Field | Default | Description |
| --- | --- | --- |
| `on` | | Required. The columns that become rows. Takes **columns or a rule**. |
| `index` | | The columns to keep as they are. |
| `variable_name` | `variable` | The name of the column that holds the former column names. |
| `value_name` | `value` | The name of the column that holds the values. |

### resample

Brings the rows to regular steps of time: one row for each hour, day, or month, without gaps.

```yaml
- resample:
    column: started_at
    every: hour
    by: [district]
    values:
      trip_id: {aggregate: count, fill: zero}
      temperature: {aggregate: mean, fill: linear}
```

| Field | Default | Description |
| --- | --- | --- |
| `column` | | Required. The date or the time that says which step a row belongs to. In the result, it holds the start of each step. |
| `every` | `day` | `minute`, `hour`, `day`, `week` (from Monday), `month`, `quarter`, or `year`. |
| `by` | | Columns that form a group. Each group gets steps of its own, from its first one to its last one. |
| `values` | | Required. Maps each column to what becomes of it. Other columns are left out. |

Each entry in `values` has the following fields:

| Field | Default | Description |
| --- | --- | --- |
| `aggregate` | | Required. How several rows of a step become one: `sum`, `mean`, `min`, `max`, `first`, `last` (both by time), or `count`, which counts the values that aren't null. |
| `fill` | Stays empty | What a step without a value gets: `zero`, `forward` (the value before), `backward` (the value after), or `linear` (on a line between the two). |

The rows of the result are sorted by the columns in `by`, and then by time. Rows without a time are left out.
A mistyped date, such as one in the year 26, gives a row for each step since then, so [filter](#filter) such dates first.

### transpose

Swaps rows and columns.

```yaml
- transpose: {names: metric, columns: [roc_auc, f1], into: model}
```

| Field | Default | Description |
| --- | --- | --- |
| `names` | | Required. The column whose values become the names of the new columns. Each value must be there once. |
| `columns` | Found in the data | Those values. Without them, the columns are known only after a build, as for [`pivot`](#pivot). |
| `into` | `column` | The column that gets the old names. |
