---
title: "Reports"
description: "The fields of a report file: its items, the charts with their settings, tables, and texts."
---

A report is a YAML file in the folder `reports`, such as `reports/demand.yaml`. The name of the file has lower-case letters, digits, `-`, and `_`, and is a part of the address of the page.
Files in folders below `reports` are not read. See [Share results in a report](../operate/reports.mdx) for how to make one in the Studio.

```yaml title="reports/demand.yaml"
title: Trips in the city
description: How much people ride, when, and where they start.

items:
  - type: chart
    title: Trips
    dataset: trips
    kind: figure
    width: quarter

  - type: chart
    dataset: station_days
    kind: line
    x: day
    y: trips
    measure: mean
    every: month
    references:
      - value: 8
        label: Goal

  - type: table
    title: The busiest stations
    query: |
      SELECT name, trips_per_day
      FROM stations_ranked
      ORDER BY trips_per_day DESC
    rows: 8
```

| Field | Type | Description |
| --- | --- | --- |
| `title` | Text | Required. The heading of the page. |
| `description` | Text | One or two sentences below the title. |
| `viewers` | Boolean | `true` also shows the numbers in `prod` to people who may not see rows. See [Decide who sees the numbers](../operate/reports.mdx#decide-who-sees-the-numbers). Default: `false`. |
| `send_to` | List of names | The email channels that get the report, with its numbers, after each build in `prod` that renewed its data. It counts only on `main`. A name that isn't an [email channel](../operate/notifications.md#add-a-channel) of the project gets nothing. See [Send a report by email](../operate/reports.mdx#send-a-report-by-email). |
| `filters` | List | The columns by which readers can filter the page. Each one has a `column`, and a `label` if the filter has another name. See [Let readers filter](../operate/reports.mdx#let-readers-filter). |
| `items` | List | What the page shows, in this order. |

## Items

Every item has a `type`, and these fields:

| Field | Type | Description |
| --- | --- | --- |
| `title` | Text | Its heading. A chart without one says what it shows. |
| `hide_title` | Boolean | `true` leaves the heading out on the page, which gives the rest more room. An email still has it. |
| `note` | Text | A sentence below the heading, such as how a number is counted. |
| `place` | `x`, `y`, `width`, and `height` | Where it stands and how large it is. See [Places](#places). |
| `width` | `quarter`, `third`, `half`, `two_thirds`, or `full` | How much of a row it takes. It counts only without a `place`. Default: `half`, and `full` for a text. |

### Places

A page has 12 columns, and rows that are 40 pixels high. `x` and `y` count columns and rows from 0, and `width` and `height` say how many of them an item takes:

```yaml
- type: chart
  dataset: trips
  kind: figure
  place: {x: 0, y: 0, width: 3, height: 4}
```

- **You don't need places** in a file that you write yourself. Items without one follow each other in the order of the file, each as wide as its `width` says and as high as it needs to be. Once somebody arranges the page in the Studio, every item has a place.
- **An item without a place stands below the ones that have one**, so what you add to the file later is at the end of the page.
- **The page has no gaps.** An item moves up as far as it can, and down when another one has its place.
- **A text can be higher than its place.** What is below it then moves down.
- **A phone and an email** show the items in the order of the file. The Studio writes them in the order in which people read the page.

### What an item shows

A `chart` and a `table` also say what they show:

| Field | Type | Description |
| --- | --- | --- |
| `dataset` | Name | A dataset that holds a table. |
| `query` | Text | One `SELECT` over the datasets, in the place of `dataset`. It follows the rules of the [Query page](../operate/explore-data.mdx#query-all-datasets-with-sql). |
| `filters` | List | Keeps the rows that fit every filter. Each one has a `column`, an `op`, and a `value`, as in `{column: spend, op: gt, value: 500}`. |

`op` is one of `eq`, `ne`, `lt`, `le`, `gt`, `ge`, `contains`, `starts_with`, `"null"`, and `not_null`. The last two take no value. Write `"null"` with quotes, because it means nothing at all in YAML without them.

### chart

| Field | Type | Description |
| --- | --- | --- |
| `kind` | See below | Required. |
| `x` | Column | The horizontal axis. Every kind but `figure` needs it. |
| `y` | Column | What is measured. Counting rows needs none. |
| `measure` | `count`, `sum`, `mean`, `median`, `min`, `max`, or `distinct` | What is taken of `y`. Default: `count`, the number of rows. |
| `color` | Column | One color for each of its values. |
| `row` | Column | For a `heatmap`: the vertical axis. |
| `every` | `auto`, `hour`, `day`, `week`, `month`, `quarter`, or `year` | How long each place on an axis with times is. Default: `auto`. |
| `bins` | Integer, 2 to 200 | About how many places an axis with numbers has. Default: `20`. |
| `limit` | Integer, 1 to 100 | How many values an axis with text shows, the highest first. Default: `20`. |
| `share` | Boolean | Shows each color as its share of the whole. For `bar` and `area` with a `color`, and with `count` or `sum`. |
| `log` | Boolean | A logarithmic axis for what is measured. Not for areas, and not for bars that stand on each other. |
| `references` | List | Lines across the chart, each with a `value` and a `label`. A `figure` is compared with the first one, as its goal. |
| `trend` | Column | For a `figure`: a column with dates. The number is then the one of the last period, next to how it changed. `every` says how long a period is. |

| `kind` | Shows |
| --- | --- |
| `bar`, `line`, `area` | A value for each place on the axis. |
| `histogram` | How the values of `x` are distributed. |
| `scatter` | `x` against `y`, with a dot for each row. |
| `box` | How the values of `y` spread for each `x`. |
| `heatmap` | A value for each pair of `x` and `row`, as the strength of a color. |
| `figure` | One number for all rows. |

### table

```yaml
- type: table
  title: Trips by district and rider
  query: |
    SELECT district, rider, COUNT(*) AS trips, COUNT(*) AS part, AVG(minutes) AS minutes
    FROM trips
    GROUP BY district, rider
    ORDER BY district, rider
  shares: [part]
  totals:
    - column: trips
    - column: part
  subtotals: district
  colors:
    - {column: minutes, op: gt, value: 30, color: red}
    - {column: trips, color: green}
```

| Field | Type | Description |
| --- | --- | --- |
| `rows` | Integer, 1 to 500 | How many rows it shows. To choose which ones, sort them in a `query`. Default: `20`. |
| `shares` | List of columns | Shows the numbers of these columns as their share of the sum of all rows. To show both the number and its share, select the column twice in a `query`. |
| `totals` | List | The last row. Each entry has a `column` and a `measure`, which is `sum`, `mean`, `median`, `min`, `max`, `count`, or `distinct`. Default: `sum`. |
| `subtotals` | Column | Also shows the `totals` for each value of this column, below its rows. |
| `colors` | List | Colors the cells of a column. See [Colors](#colors). |

Totals, subtotals, and shares are taken of all rows of the dataset or the query, also of the ones beyond `rows`:

- **A mean is a mean of rows.** If the rows of a `query` are averages already, their mean is an average of averages, which gives a small group as much weight as a large one. Take such a total from the dataset, for example in a key figure.
- **Missing values are left out** of a sum, a mean, a median, and the smallest and largest value. The mean of `2`, `4`, and a missing value is `3`. A column in which every value is missing has no total, and shows `–`. What is no number (`NaN`) counts as missing.
- **`count` counts rows**, also the ones without a value. `distinct` counts a missing value as one more value. Both are the same as in a chart, and they are the only ones for text and times.
- **Columns that aren't in `totals`** stay empty in these rows. A `sum` of a column that isn't made of numbers is an error of the [check](../build/edit-flows.mdx). True and false count as 1 and 0.
- **`subtotals` puts the rows with the same value together**, in the order of the first row of each. Otherwise, the rows keep the order of the query. A missing value has a subtotal of its own.
- **A share needs a sum other than 0.** Without one, the cell shows `–`.

#### Colors

An entry without `op` is a scale: it colors every number of the column, from pale for the lowest one in the table to strong for the highest one. An entry with `op` is a rule, and colors only the cells that fit it. The first rule that fits a cell counts, and the scale colors the others.

| Field | Type | Description |
| --- | --- | --- |
| `column` | Column | Required. |
| `op` | `lt`, `le`, `gt`, `ge`, `eq`, or `ne` | How a rule compares the cell with `value`, as in a filter. |
| `value` | Number, text, or date | What a rule compares the cell with. In a column of `shares`, the rule compares the share: `0.05` is 5%. |
| `color` | `blue`, `green`, `yellow`, or `red` | Default: `blue`. |

The value of a cell always stays readable, on paper and in dark mode too. Totals have no color.

### text

| Field | Type | Description |
| --- | --- | --- |
| `text` | Text | Required. Markdown, without pictures. [Links to flows and datasets](../concepts/projects.md#describe-a-project) work as in a README. |

## Related pages

- See [Explore data](../operate/explore-data.mdx#draw-a-chart) for how charts treat times, numbers, and text.
- See the [bike share example](../examples.md) for two reports that use every field.
