---
title: "Forecast series over time"
description: "Let a train_forecast transform learn how one or many series go on, compare algorithms in backtests, forecast the next steps with a range, and try other plans."
---

How many trips will start at each station next week? How much will each shop sell in the next three months? Such questions are about series: numbers over time, for one thing or for many.
A `train_forecast` transform learns from the past of all series, and a `forecast` transform gives their next steps, each with a range.

!!! tip

    If each row stands for itself and only happens to have a date, [train a model](train.md) instead, and [divide the rows by time](train.md#choose-how-the-model-is-validated).

## Add both transforms

```yaml title="flows/outlook.yaml"
transforms:
  learn_stations:
    type: train_forecast
    inputs: {data: station_days}
    outputs: {model: station_outlook_model}
    target: trips
    time: day
    series: [station_id] # (1)!
    horizon: 7 # (2)!
    known: [temperature, rain_mm, docks]
    holidays: [DE]

  forecast_stations:
    type: forecast
    inputs: {model: station_outlook_model, data: station_days, future: days_ahead}
    outputs: {data: station_outlook}
```

1.  Each station is a series of its own. Without `series`, all rows are a single one.
2.  Seven steps ahead. A step is a day here, because that's how far most rows are apart.

In the Studio, click the plus on a dataset and choose **train_forecast** under **Models**. Then click the plus on the model and choose **forecast**.

The data is a long table: one row for each series and step, with the number to forecast in one column. If the series stand side by side in columns, turn them into rows with [`unpivot`](../reference/ops.md#unpivot) first.

## Say what the columns mean

| Field | Name here |
| --- | --- |
| `target` | The number to forecast. |
| `time` | The date or the time. |
| `series` | What tells the series apart, such as the shop and the product. |
| `known` | What you know in advance, such as prices, promotions, and opening hours. What never changes within a series, such as the size of a shop, belongs here as well. |
| `observed` | What nobody knows in advance, such as the number of visitors. Only its last value before the forecast counts. |

Other columns play no part. With `holidays`, you name countries such as `DE`, or a part of one such as `DE-BY`. The model then knows the holidays, and the days just before and after them.

!!! warning

    Put a column under `known` only if you'll really have its values. A model that learned from the real number of visitors looks great in its backtests, and is of no use once it has to forecast without it.

## Steps and gaps

The rows are brought to regular steps before anything learns from them. How long a step is comes from the rows, or from `every`: a minute, 5, 15, or 30 minutes, an hour, a day, a week, a month, a quarter, or a year.

- **A step without a row** gets a value on a straight line between its neighbors. Set `missing` to `zero` if no row means that nothing happened, as for sales. `last` repeats the value before, and `empty` leaves the step out. A value that was filled in is never used to measure the model.
- **Several rows in one step** are an error, because they often mean that a column is missing under `series`. If they belong together, say in `aggregate` how they become one, such as `sum`.
- **A series that ends early** goes on as `missing` says until the last step that any series has. All forecasts start at the same time.

If your numbers arrive late, set `gap`. With `gap: 2`, a forecast that is made on Monday starts on Thursday, and the backtests leave out the same days.

## Choose what is compared

As with [`train_auto`](train-auto.md), a preset names the algorithms, or you list your own in `algorithms`:

| Preset | Compares |
| --- | --- |
| `quick` | A linear model and LightGBM. This is the default, and takes seconds. |
| `statistical` | Exponential smoothing, ARIMA, Theta, and Croston. |
| `best` | All of them and more boosted trees, with a search for parameters, and the average of the best three. This can take long. |

There are two kinds of algorithms:

- **Learned from all series together:** `linear`, `random_forest`, `extra_trees`, `lightgbm`, `xgboost`, `catboost`, and `neural_net`. They see the last values, the same step of earlier seasons, the means of the last weeks, the calendar, and the columns that you named. A new series with a short past profits from what the others did.
- **Each series alone:** `ets`, `arima`, `theta`, and `croston`. They see nothing but the numbers of the series itself, and learn again with each forecast. A preset leaves the first three out when there are more than 100 series.

Two simple ways always run along: `naive` repeats the last value, and `seasonal_naive` the last season. If nothing beats them, the version warns you.

!!! note

    `ets`, `arima`, and `theta` need the package `statsmodels`, and `holidays` needs the package of the same name. New projects have both. In an older one, [add them](../concepts/projects.md#the-python-environment) once.

## Backtests

A backtest forecasts a time in the past from what was known before it, and compares the result with what came. Three of them run by default, each as long as the horizon, one right after the other at the end of the history.

When there's something to choose, the last backtest doesn't take part in the choice. It only measures the winner, so the metrics of the version aren't flattered. With a short history, there are fewer backtests. Set `backtests` to fix their number.

| Metric | Meaning |
| --- | --- |
| `mase` | The mean error of each series, divided by what it usually changes from one season to the next. Every series counts the same, whatever its size. This is the default. |
| `wape` | All errors together as a share of all values together. Large series count more. |
| `smape` | The mean error as a share of the size of both numbers, from 0 to 2. |
| `rmse`, `mae` | The error in the unit of the target. |
| `mape` | The mean error as a share of the true value. Only if no value is zero. |

To choose by another metric, set `metric`. It can also be [a function of your own](train.md#use-a-metric-of-your-own), which gets the forecast rows with the target and the `prediction`.

## Read the page of the model

The page opens with the **Forecast** tab:

![The Forecast tab of station_outlook_model: the trips of one station with the forecasts of three past weeks and of the coming one, each with its range, the forecast of each day as a table, and below them the error by distance and the backtests](../images/model-forecast.png)

- **The chart** shows one series: what came, what the backtests forecast for it, and what comes next. Choose another series above it, or click one in the table below.
- **The table** under the chart has the same numbers for each step to come.
- **By distance** shows how much worse a forecast gets the further ahead it looks.
- **Backtests** lists the times that were forecast, and which of them chose the algorithm.
- **By series** has the metrics of each series. Click a metric to bring the worst series to the top.

You need the `dataset:preview` scope to see the values. Without it, the page shows only how good the forecasts are.

### Try other plans

What if the promotion runs a week longer? If the model looks at columns that are known in advance, you can try:

1. Under the chart, click **Try other plans**. A row for each column appears, with a value for every step.
2. Change the values. The arrow beside a name takes the first value for every step.
3. Click **Forecast with these plans**. The chart shows the new forecast beside the usual one.

Nothing is saved. Where nobody has given a value yet, the last season is repeated, and the column is marked as **assumed**.

## Forecast the next steps

A `forecast` transform starts after the last value of the target in its input `data`. The model isn't trained again for that, so it can forecast every night and learn once a month.

If the model has `known` columns that change, the forecast needs their values for the steps to come. There are two ways:

- Wire a table with them to the input `future`. If it has no column for the series, such as the weather of a city, its rows count for all of them.
- Append rows to `data` in which the target is empty.

The result has the columns of `series` and `time`, and these:

| Column | Holds |
| --- | --- |
| `prediction` | The forecast. A series that was never negative never gets a negative one. |
| `prediction_low`, `prediction_high` | The range that holds the truth in 90% of the cases. Change the share with `interval` of the `train_forecast` transform, or set it to `null` for no range. |

With `history: true`, the past comes along with the target, which is what a chart needs.

The range comes from the errors of the backtests. It gets wider with the distance, and it's a multiple of what each series usually changes. With a single short series, it rests on few errors, so take it as a hint.

## Measure a forecast later

An [`evaluate`](evaluate-and-score.md) transform asks the model from each time on at which a new horizon began since its training, and compares its answers with what came:

```yaml
judge_stations:
  type: evaluate
  inputs: {model: station_outlook_model, data: station_days}
  outputs: {evaluation: station_judgement}
```

Give it the whole history, and not only the new rows, because each forecast needs what came before. If there are no newer rows than the ones that the model learned from, it measures the last horizon and warns you.

To measure forecasts as they were made at the time, [keep them](monitor.md) and set `recorded: true`.

## Limits

- A step is a calendar day, also on weekends. For data of working days only, the weekends are filled in and forecast as well. Filter them out afterwards.
- A forecast says how far off it can be for each step by itself, and not for the sum of several steps.
- [Drift](monitor.md) and the explanations of [single rows](explain.md) aren't available for forecasts.

## Related pages

- See the [bakery example](../examples.md#forecast-with-the-bakery-example) for a project that turns a forecast into a plan.
- See [Manage model versions](versions.md) to compare versions and to promote one.
- See the transform reference for every field of [`train_forecast`](../reference/transforms.md#train_forecast) and [`forecast`](../reference/transforms.md#forecast).
