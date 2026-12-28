---
title: "Reports"
description: "The fields of a report file: its items, the charts with their settings, tables, and texts."
---

A report is a YAML file in the folder `reports`, such as `reports/demand.yaml`. The name of the file has lower-case letters, digits, `-`, and `_`, and is a part of the address of the page.
Files in folders below `reports` are not read. See [Share results in a report](../operate/reports.md) for how to make one in the Studio.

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
| `viewers` | Boolean | `true` also shows the numbers in `prod` to people who may not see rows. See [Decide who sees the numbers](../operate/reports.md#decide-who-sees-the-numbers). Default: `false`. |
| `items` | List | What the page shows, in this order. |

## Items

Every item has a `type`, and these fields:

| Field | Type | Description |
| --- | --- | --- |
| `title` | Text | Its heading. A chart without one says what it shows. |
| `width` | `quarter`, `third`, `half`, `two_thirds`, or `full` | How much of a row it takes. A small screen shows most items below each other. Default: `half`, and `full` for a text. |

A `chart` and a `table` also say what they show:

| Field | Type | Description |
| --- | --- | --- |
| `dataset` | Name | A dataset that holds a table. |
| `query` | Text | One `SELECT` over the datasets, in the place of `dataset`. It follows the rules of the [Query page](../operate/explore-data.md#query-all-datasets-with-sql). |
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
| `references` | List | Lines across the chart, each with a `value` and a `label`. |

| `kind` | Shows |
| --- | --- |
| `bar`, `line`, `area` | A value for each place on the axis. |
| `histogram` | How the values of `x` are distributed. |
| `scatter` | `x` against `y`, with a dot for each row. |
| `box` | How the values of `y` spread for each `x`. |
| `heatmap` | A value for each pair of `x` and `row`, as the strength of a color. |
| `figure` | One number for all rows. |

### table

| Field | Type | Description |
| --- | --- | --- |
| `rows` | Integer, 1 to 500 | How many rows it shows. To choose which ones, sort them in a `query`. Default: `20`. |

### text

| Field | Type | Description |
| --- | --- | --- |
| `text` | Text | Required. Markdown, without pictures. [Links to flows and datasets](../concepts/projects.md#describe-a-project) work as in a README. |

## Related pages

- See [Explore data](../operate/explore-data.md#draw-a-chart) for how charts treat times, numbers, and text.
- See the [bike share example](../examples.md) for two reports that use every field.
