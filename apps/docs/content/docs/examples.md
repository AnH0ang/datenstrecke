---
title: "Example projects"
description: "Three projects with demo data to start from: churn, which is small, bakery, which forecasts sales, and bikeshare, which uses every feature of the engine."
icon: FolderGit2
---

datenstrecke comes with three example projects. All of them create their own demo data, so you can build them right away, and you can change every part of them.

| Example | Use it to | Size |
| --- | --- | --- |
| **Churn** (`churn`) | Learn how a project works. The [quickstart](quickstart.md) walks through it. | 2 flows, 8 transforms, 1 model |
| **Bakery** (`bakery`) | Forecast series over time, and turn a forecast into a plan. | 3 flows, 8 transforms, 2 models |
| **Bike share** (`bikeshare`) | See a larger project, or look up how to write something. | 7 flows, 76 transforms, 8 models |

To create one in the Studio, click **New project** on the **Projects** page, select **Example**, and choose one under **Which example**. On a laptop, name it as the template:

```bash
uvx datenstrecke init bikeshare --template bikeshare
```

The next sections show the demo project and the bakery example. The rest of this page is a tour of the bike share example.

## Look around in the demo project

The demo project is the churn example, ready to look at. Everybody who may [create projects](reference/scopes.md) has one of their own:

- **Without a project**, the first page of the Studio offers it. Click **Open the demo**.
- **Later**, click **Help** in the sidebar, and then click **Guide through the demo project**.

The first time, the Studio creates the project and starts to build it in `prod`, which takes about a minute. After that, the same button opens the project that you have. It has the badge **Demo** and is a normal project otherwise: change what you like, and delete it when you don't need it anymore. The next click makes a new one.

A guide starts with it. Each step is a card beside what it explains, which has a line around it. Click **Next** to go through all of it, at your own pace. The page of the next step opens by itself:

![The canvas of the demo project, and beside it the first card of the guide, which says how to read a flow](images/guide.png)

You don't have to wait for the first build. As long as a page has no data yet, the card shows a picture of what will be there, and the page fills by itself when the data is built.

| Part | Shows |
| --- | --- |
| **Read a flow** | Datasets, transforms, and what a build does |
| **Follow what ran** | Runs, such as the first build |
| **Look into the data** | The page of a dataset, its checks, every check in one place, and SQL |
| **Judge a model** | The measures of a version, and why it decides as it does |
| **Share the results** | A report |
| **Change something safely** | Branches, and how a change reaches `prod` |
| **Let it run by itself** | Triggers and notifications |
| **Start a project of your own** | The way to your own data |

To jump to another part, click the name of the part on the card. You can use the page in the meantime, and go somewhere else in the project: the card waits in the corner, and **Show this step** brings you back. When you close the card, **Getting started** in the sidebar and on the **Overview** page still lists the parts, and shows which ones you have seen. To put that away too, click **Getting started** in the sidebar, and then click **Hide**. **Help** brings it back.

Somebody who can't create projects, such as a colleague who was invited to one, gets the guide in the project that is open: **Help** calls it **Guide through this project**. The browser remembers how far you are.

## Forecast with the bakery example

A chain with eight bakeries sells five products. How much should each shop bake tomorrow, and what will the chain earn in the next three months? The demo data is three years of sales, which end on the day before you create the project:

```mermaid
flowchart LR
  sales["<b>sales</b><br>One row for each shop, product, and day, also for the days to come"]
  baking["<b>baking</b><br>How much will each shop sell in the next two weeks, and how much should it bake?"]
  outlook["<b>outlook</b><br>What will each product earn in the next three months?"]
  sales --> baking
  sales --> outlook
```

The two models show two kinds of forecasts:

| | `sales_model` in `baking` | `revenue_model` in `outlook` |
| --- | --- | --- |
| Series | 40, one for each shop and product | 5, one for each product |
| Step and horizon | 14 days | 3 months |
| Algorithms | Learned from all series together, so a new shop profits from the others | Each series alone, which suits a short history |
| Known in advance | Promotions, closed days, holidays, and where the shop is | Nothing |

A build takes about half a minute. Then try this:

- **Read the plan.** The report **What comes next** shows the sales so far and the expected ones, and the trays for each day.
- **Try other plans.** On the page of `sales_model`, [change the discount](models/forecast.md#try-other-plans) of the coming days and compare both forecasts.
- **Plan a promotion.** Add a line to `promotions.csv`, which is an uploaded file in the Studio and in the folder `data` on a laptop. Then build `baking_plan` again. The model isn't trained again for that.
- **Take less risk.** With the parameter `buffer`, you choose how far the plan goes toward the upper end of the range.

Two details are worth a look, because they often go wrong with data of your own. The dataset `sales_days` has rows for the days to come, in which only `sold` is empty. That's how the model learns about planned promotions. And `add_up_months` leaves out the month that has just begun and the shop that is new, because both would look like a sudden change.

## What the bike share project does

A city runs a bike share with 24 stations and 300 bikes. The project answers six questions, and each one has a flow of its own that reads what the first flow cleans:

```mermaid
flowchart LR
  sources["<b>sources</b><br>Cleans the raw data of every system"]
  demand["<b>demand</b><br>How many trips start at each station next week?"]
  outlook["<b>outlook</b><br>How do the trips of each station, and of the whole city, go on?"]
  maintenance["<b>maintenance</b><br>Which bikes will break down soon?"]
  triage["<b>triage</b><br>How urgent is an open repair ticket?"]
  reports["<b>reports</b><br>What do citizens report, and where?"]
  patterns["<b>patterns</b><br>Which kinds of trips are there, and which ones are odd?"]
  sources --> demand
  sources --> outlook
  demand --> outlook
  sources --> maintenance
  sources --> triage
  sources --> reports
  sources --> patterns
```

| Flow | Model | Writes |
| --- | --- | --- |
| `demand` | A regression, tuned and compared with a simple rule | A forecast as Parquet, a growing Delta table, and a report as CSV |
| `outlook` | Two that forecast series: one for each station and day, and one for the hours of the whole city | The past and the coming week of each station as Parquet |
| `maintenance` | A classifier with two classes, trained by a Python function | Work orders into a database, after a person approves them |
| `triage` | A classifier with three classes, chosen from three algorithms again whenever there are new tickets | The open tickets with their priority as JSON |
| `reports` | None. It brings texts that people wrote by hand into order, without a line of code | Figures for each district as CSV |
| `patterns` | Two that learn without a target: one for clusters, and one for anomalies | The oddest trips as JSON |

## Build it

A build of everything takes less than a minute. On a branch, it runs to its end.

In `prod`, the step `plan_workshop` waits, because the dataset `work_orders` has an `approval` check. Approve it in the inbox, or on the command line:

```bash
uv run datenstrecke build --env prod --approve work_orders
```

The demo data ends on the day before you create the project. Some days later, the `freshness` check of `trips` starts to warn that no new trips arrived. That's what the check is for, and it doesn't stop a build.

## Find a feature

### Data in and out

| Feature | Where to look |
| --- | --- |
| Many Parquet files as one table | `trips_app` in `sources` |
| CSV with options, and a parameter in a path | `archive_file` in `sources` |
| Several files with a column that names the file of each row | `trips_app` in `sources` |
| Arrow, NDJSON, and JSON files | `weather_wide`, `ticket_reports`, and `holidays` in `sources` |
| A database table that is read once, and a query that is read once a day | `stations` and `bikes` in `sources` |
| An uploaded file | `holidays` in `sources` |
| A small table that is typed in | `repair_times` in `triage` |
| A file for each day | `demand_forecast` in `demand` |
| A Delta table that is merged by key | `demand_history` in `demand` |
| Rows that are appended to a database table | `work_orders` in `maintenance` |

### Transforms

| Feature | Where to look |
| --- | --- |
| Bring an old export into shape: `rename`, `cast`, `with_columns` | `adapt_archive` in `sources` |
| Combine two systems without counting twice: `concat`, `unique`, `drop_nulls` | `stack_trips` and `combine_trips` in `sources` |
| Turn columns into rows and fill gaps: `unpivot`, `fill_null`, `sort` | `stack_weather` and `tidy_weather` in `sources` |
| Find the last measurement before an event: `join_asof` | `add_weather` in `sources` |
| Keep the rows that another table knows, and add the days without any: `join` with `semi` and `left` | `fill_days` in `demand` |
| Rank the first ten: `group_by`, `sort`, `limit` | `rank_stations` and `pick_busiest` in `demand` |
| Group ops, comment on one, and leave one out | `adapt_archive` and `combine_trips` in `sources`, `rank_stations` in `demand` |
| Turn a list into columns: `explode`, `pivot` | `count_faults` in `maintenance` |
| Take a text from a list, and see whether an item is there: `from_list` | `add_up_repairs` in `triage` |
| One row for each hour, also for hours without a trip: `resample` | `count_hours` in `demand` |
| Clean texts, read dates in two formats, and take a text apart: `clean_text`, `parse_dates`, `extract`, `unpack`, `split_column` | `clean_reports` in `reports` |
| Set rows aside that can't be read: `filter` with `rest` | `clean_reports` in `reports` |
| Take a web address and an e-mail address apart: `url_parts`, `email_parts` | `hide_people` in `reports` |
| Hide who sent something: `hash`, `mask` | `hide_people` in `reports` |
| Working days since a date, and two working days after it: `date_diff`, `date_shift` | `judge_reports` in `reports` |
| Find a place by its distance, by a name with typing errors, and by its area: `join_near`, `join_fuzzy`, `join_area` | `find_station`, `match_name`, and `find_zone` in `reports` |
| See what has no match on both sides of a `join` | `add_bikes` in `reports` |
| Join what happened within three days: `join` with `where` | `find_tickets` in `reports` |
| Keep the rows that two tables have in common: `compare_rows` | `compare_newest` in `reports` |
| A condition with a group and with the last seven days | `pick_urgent` in `reports` |
| Compare with earlier rows, treat outliers, and sort into bins: `window`, `outliers`, `bin`, `scale` | `judge_reports` in `reports` |
| If, then, else: `case` | `judge_reports` in `reports` |
| A pivot that finds its columns in the data, with two aggregates | `count_urgencies` in `reports` |
| Swap rows and columns: `transpose` | `turn_figures` in `reports` |
| The newest three of each group, and a random sample: `top`, `sample` | `newest_reports` and `draw_reports` in `reports` |
| Send the other rows of a filter to a dataset of their own, and order a queue: `filter`, `sort` | `pick_urgent` and `queue_urgent` in `reports` |
| Moving means, and changes since the week before: `window` | `smooth_demand` in `demand` |
| One SQL statement over several tables | `describe_bikes` in `maintenance` |
| Python code in the flow | `label_breakdowns` in `maintenance` |
| A Python function with several results | `separate_trips` in `sources` |
| A Python function that reads the context of the run | `plan_ahead` in `demand` |
| Copy a dataset to another place | `publish_history` in `demand` |

### Models

| Feature | Where to look |
| --- | --- |
| A search for parameters, measured on a dataset of its own | `train_demand` in `demand` |
| Single features prepared in their own way: a gap that becomes 0 or a flag, a day of the year on a circle, the words of a note, and a category for boosted trees | `train_demand` in `demand` and `train_priority` in `triage` |
| Only the columns that say more than chance, and boosted trees that stop early | `train_priority` in `triage` |
| A range around each prediction, rows that count less with age, and a monotonic feature | `train_demand` in `demand` |
| Cross-validation that keeps the rows of a bike together, corrected probabilities, and training with a Python function | `train_breakdown` in `maintenance` |
| Several algorithms and their average, balanced classes, and a model that is trained again by itself | `train_priority` in `triage` |
| Clusters, with the best number of them and names | `find_kinds` in `patterns` |
| Anomalies, with the reasons of each | `learn_usual` and `mark_trips` in `patterns` |
| A forecast of many series, with the weather, holidays, and a search, and its next week | `learn_stations` and `forecast_stations` in `outlook` |
| A forecast of one series whose numbers arrive late, added up from several rows | `learn_rush` in `outlook` |
| A metric of your own | `evaluate_breakdown` in `maintenance` |
| A Python function that returns a model, and one that compares two models | `fit_baseline` and `compare_models` in `demand` |
| Forecasts that are measured once the truth is known | `match_outcomes` and `evaluate_forecasts` in `demand` |
| Metrics by district and weekday, and a learning curve | `evaluate_demand` and `train_demand` in `demand` |
| A threshold from a parameter, the profit of a repair in time, and a fairness report | `evaluate_breakdown` in `maintenance` |
| The reasons of each prediction | `score_bikes` in `maintenance` |
| A rule that overrides the model, and an expectation on a segment | `judge_tickets` and `ticket_priorities` in `triage` |
| Three parts, parts that keep the rows of a bike together, and parts by time | `split_demand` in `demand`, `split_bikes` in `maintenance`, and `split_tickets` in `triage` |

### Checks and operation

| Feature | Where to look |
| --- | --- |
| Most checks on one dataset, with bounds that warn before others block | `trips` in `sources` |
| Bounds that are learned from earlier builds, for the number of rows and for a median | `trips` in `sources` |
| Values that exist in another dataset, with a tolerance for typing errors | `reports_clean` in `reports` |
| A schema that others rely on | `demand_forecast` in `demand` |
| Bounds for the metrics of a model | `demand_evaluation` and `demand_model` in `demand` |
| Drift against the training data | `bike_risks` in `maintenance` |
| Drift with another measure, and with bounds for a single column | `demand_forecast` in `demand` |
| An approval | `work_orders` in `maintenance` |
| Parameters of every type, with other values in `prod` and on branches | `datenstrecke.yaml` |
| A transform that is left out of every build | `export_repairs` in `triage` |
| Notes on the canvas | `weekdays` in `demand` and `classes` in `triage` |
| A group of nodes in another group | `fit_baseline` in `demand` |
| A trigger with parameters of its own | `saturday_workshop` in `datenstrecke.yaml` |
| Triggers that start on new files, on the result of a query, after another trigger, and by a call | `new_reports`, `fleet_changed`, `repair_times`, and `tickets_sent` in `datenstrecke.yaml` |
| Rules that send some events to one group and some to another | `notify` in `datenstrecke.yaml` |
| Tests with several inputs, several outputs, and lists | `tests/` |
| A notebook that reads datasets and a model | `notebooks/explore_demand.py` |
| Reports with every kind of chart, one of them for viewers | `reports/demand.yaml` and `reports/fleet.yaml` |
| Tables with totals, subtotals, shares, and colors | `reports/demand.yaml` |
| Filters for readers, and a key figure with a trend and a goal | `reports/demand.yaml` |
| A page on which every item has its place | `reports/fleet.yaml` |
| A report that goes out by email after a build | `reports/fleet.yaml` |
| Owners, tags, and certified datasets | `trips` in `sources` and `station_days` in `demand` |
| A dataset that [another project may read](operate/share-data.md) | `station_days` in `demand` |
| A deprecated dataset that names its replacement | `station_days_sample` in `demand` |
| What takes a second person, turned off | `review` in `datenstrecke.yaml` |
| A README with links to flows and datasets | `README.md` |
| [Rules](build/assistant.mdx#give-the-project-rules) for the assistant and other agents | `AGENTS.md` |

The example leaves out what needs an account or a server, such as the [connections](reference/connections.md) to S3, Google Cloud Storage, and Azure, to SharePoint, Nextcloud, and an SFTP server, to Google Sheets and HubSpot, and to a web service. To try one, change where the connection `warehouse` leads. The flows stay as they are.

## Related pages

- See [Quickstart in the Studio](quickstart.md) and [Quickstart on a laptop](quickstart-cli.md) to build the churn example step by step.
- See [Projects](concepts/projects.md) for the files of a project.
- See the [transform reference](reference/transforms.md) for every field.
