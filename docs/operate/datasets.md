---
title: "Look at datasets"
description: "Inspect the schema, the statistics, the rows, the checks, and the history of every dataset of a project."
---

Every dataset that holds rows shows up on the **Datasets** page.
Use it to see what a build wrote, to find a column, and to check whether the data of an environment is current.

![The Datasets page with one row per dataset: its flow, its state, the result of its checks, its rows, its size, and its last build](../images/datasets.png)

## Find a dataset

The list shows the datasets of the environment that the branch switcher names.
To narrow it down, do one of the following:

- Enter a name, a part of a description, or a column name in the search field. The search also finds columns.
- Click **Stale** to see the datasets whose snapshot doesn't match their definition.
- Click **Failing checks** to see the datasets with a failed check.
- Choose an owner, a tag, or a label. These filters show up once a dataset of the project has one.

The search and all filters are part of the address, so you can send the filtered list to somebody, and going back from a dataset brings you to the same list.

The **State** column shows one of the following values:

| State | Meaning |
| --- | --- |
| **Current** | The snapshot matches the transform that writes the dataset and what it reads. |
| **Stale** | Something changed. Point to the state to see the reason. |
| **Never built** | The dataset has no snapshot in this environment. |
| **Read in place** | A dataset that is read from files. The files are scanned where they are, so there's no snapshot. |
| **Typed in** | A [typed table](../reference/datasets.md#typed-tables). Its rows stand in the flow file, so there's no snapshot. |

In `prod`, a dataset can also be **Too old**: its snapshot is older than its [highest age](#say-how-old-a-dataset-may-get), which stands below the time of the last build.

To bring everything up to date, click **Build all**.

### Search all projects

To find something without knowing which project has it, press <kbd>Cmd+K</kbd> and enter a part of its name.
The search finds the datasets, models, reports, flows, and columns on `main` of every project whose flows you can read. It looks at names, descriptions, owners, tags, and labels.

![The command bar in the churn project after entering trips: the datasets of the bikeshare project, first the certified one](../images/search-projects.png)

With several words, all of them must fit, in any order. The name of a project is one of them, as in `churn customers`.
To look in one place only, write it before the word:

| Enter | To find |
| --- | --- |
| `tag:finance` | Datasets with a tag that contains `finance`. |
| `owner:anna` | Datasets whose owner contains `anna`. |
| `trust:certified` | Certified datasets. `trust:deprecated` works the same way. |

A column is found if it has a description, or once `prod` has a snapshot that holds it. The latter needs the `dataset:read` scope in `prod`.

## Inspect a dataset

Click the name of a dataset to open its page.

![The Overview tab of the features dataset: nine columns with type, share of nulls, distinct values, median, range, and a small histogram, next to the facts of the current snapshot](../images/dataset-overview.png)

| Tab | Shows |
| --- | --- |
| **Overview** | The schema with statistics for each column. The tab also shows the facts of the current snapshot and the results of its checks. |
| **Data** | The rows of the current snapshot, in pages of 1,000. See [Filter and sort the rows](explore-data.md#filter-and-sort-the-rows). |
| **Charts** | A chart that you put together from the columns. See [Draw a chart](explore-data.md#draw-a-chart). |
| **Correlations** | Which columns go together, and which ones say something about a target. See [Find what goes together](explore-data.md#find-what-goes-together). |
| **Checks** | The checks of the dataset with their latest results. For checks that judge single rows, **Show the rows** lists the rows that break the check. Below them, charts show how the value of each check changed, and what was expected. |
| **Snapshots** | The snapshots of the dataset in this environment, with fingerprint, time, rows, and size. |
| **Lineage** | The datasets that this one is made from, and the ones that are made from it. You can also [follow a single column](#follow-a-column). |

On the **Snapshots** tab, you can also [open an older snapshot](compare-data.md#open-an-older-snapshot) and [compare any two](compare-data.md#compare-two-snapshots-of-a-dataset).

An evaluation has metrics and no rows, so it doesn't have the tabs **Data**, **Charts**, and **Correlations**.

## Say who answers for a dataset

A dataset can name its owner, have tags to find it by, and carry a label that says whether others should build on it:

| Label | Meaning |
| --- | --- |
| **Certified** | Somebody has checked it, and others can rely on it. It keeps its columns: a branch that removes one, or changes its type, [needs an approval](publish.md#certified-datasets). |
| **Deprecated** | Nobody should build on it any more. It can name the dataset to use instead. |

1. Switch to a branch, and open the page of the dataset.
1. On the **Overview** tab, under **Owner and tags**, click **Add** or **Edit**.
1. Enter the owner: a person, a team, or an address.
1. Optional: Enter tags, separated by commas.
1. Optional: Choose a label. For a deprecated dataset, choose what to **Use instead**.
1. Click **Save**.

The Studio writes them to the flow file as a commit. You can also change them in the inspector of the canvas, under **Owner, tags, label and age**. For a model, they are on its **Card** tab.
They count for everybody once you [publish the branch](publish.md). They aren't part of a fingerprint, so changing them rebuilds nothing.

To let another project read a dataset, see [Share data between projects](share-data.md).

The check warns about each transform, each check, and each [report](reports.md) that reads a deprecated dataset, and names the replacement. Only the transform that makes the replacement out of the old dataset gets none. A warning doesn't stop a build or a publish.

## Say how old a dataset may get

People who read a dataset count on somebody building it. To say how old its snapshot in `prod` may get:

1. Switch to a branch, and open the page of the dataset.
1. On the **Overview** tab, under **Owner and tags**, click **Add** or **Edit**.
1. Under **Highest age**, enter a whole number and a unit: `m`, `h`, `d`, or `w`. For a dataset that is built every night, `26h` leaves two hours for a late build.
1. Click **Save**, and then [publish the branch](publish.md).

When the snapshot gets older than that, the page of the dataset and the list say **Too old**. To get a message as well, add the event **A dataset is too old** to a [rule for notifications](notifications.md#choose-when-to-send). The message names the owner.

## See the profile of a column

On the **Overview** tab, click a column.

![The profile of the spend column: a histogram with a box for the middle half of the values, the number of nulls, distinct values, zeros, and outliers, and the quantiles](../images/dataset-profile.png)

The profile shows the following statistics:

| Statistic | Meaning |
| --- | --- |
| **Nulls**, **Distinct**, **Zeros** | How many rows have no value, how many different values there are, and how many values are 0. |
| **Outliers** | Values that lie far away from the others: more than 1.5 times the distance between the two quarters below the lower or above the upper one. A column whose middle half is a single value has no outliers. |
| **5% are below** to **95% are below** | The quantiles. Half of the values lie between **25% are below** and **75% are below**. |
| **Median**, **Mean**, **Standard deviation** | The middle value, the average, and how far the values spread around it. |
| **Most frequent values** | For text and for true and false: the ten most frequent values. Click one to see its rows. |

The statistics come from all rows and are exact up to 1,000,000 rows. In larger datasets, distinct values and quantiles are estimates.

A build records the statistics. In two cases, you compute them with a click instead:

- A dataset that keeps no snapshot, such as a file that is read in place, shows the button **Compute statistics**.
- A snapshot from before datenstrecke recorded all of them shows the button **Compute them**.

To see where the column comes from, click **Lineage** in its profile.

## Follow a column

The lineage of a column says where its values come from and what is made of them, across all transforms and flows of the project.

1. On the **Lineage** tab, choose a column under **Follow a column**.
1. To go on from another dataset, click one of the columns in the lists below the graph.

The graph fades the datasets that have nothing to do with the column. Below it are three lists:

| List | Shows |
| --- | --- |
| **Comes from** | The columns that it's made of, up to the sources. |
| **Goes into** | The columns that are made of it, and the models that learn from it. |
| **Used by** | The transforms that name it, or what was made of it, with each step: a filter, the key of a join, a feature of a model. A check that names it stands here as well, with its dataset, also a check `exists_in` of another dataset. |

A column with the badge **computed** isn't handed on as it is. It's a part of an expression, such as a sum.

![The Lineage tab with the column spend: the graph with one faded dataset, and below it the column that it comes from, the column that it goes into, and the transform that uses it](../images/column-lineage.png)

The lineage follows the steps of a query, SQL, joins, splits, training, and scoring. It says so where it doesn't know how the column goes on:

- **Python code.** It isn't read, so its outputs could contain anything. The datasets after it have a yellow state in the graph.
- **SQL with parts that it doesn't know**, such as `SELECT * EXCLUDE (…)`.
- **Columns that only a build can tell**, such as the ones of a pivot. They're known after the first build.

A column that only decides which rows are there, for example in a filter, shows up under **Used by**, and not under **Goes into**.

## Do more with a dataset

The buttons at the top of the page start the following actions:

| Button | Action |
| --- | --- |
| **Open in a notebook** | Creates a notebook that loads the dataset, and opens it. See [Explore data in a notebook](../build/notebooks.md). |
| **Query** | Opens a query that reads the dataset. See [Query all datasets with SQL](explore-data.md#query-all-datasets-with-sql). |
| **Export** | Downloads all rows of the current snapshot as a Parquet, CSV, or Excel file. See [Download a dataset](#download-a-dataset). |
| **Open in flow** | Shows the dataset on the canvas. |
| **Build** | Plans a build of this dataset. |

## Download a dataset

Click **Export**, and then choose a format:

| Format | Good to know |
| --- | --- |
| **Parquet** | The file as it is in the store. It keeps every type. |
| **CSV** | Lists and structs are written as JSON, and bytes as Base64. |
| **Excel** | One sheet with at most 1,048,575 rows. Text that looks like a formula stays text, and a text is cut after 32,767 characters. |

A script can download the same files:

```bash
curl --header "Authorization: Bearer $DATENSTRECKE_TOKEN" --output features.csv \
  "https://datenstrecke.example.com/api/v1/projects/churn/nodes/features/data?env=prod&file=csv"
```

The parameter `file` is `parquet`, `csv`, or `xlsx`.

## Who can see what

Looking at data needs more than looking at a flow, and the scopes reflect that:

| To | You need |
| --- | --- |
| See schemas, statistics, correlations, check results, and lineage | `dataset:read` |
| See rows, draw charts, and run queries | `dataset:preview` |
| Download a snapshot | `dataset:export` |

The preset `viewer` role sees everything except rows. Every look at rows, every chart, every query, and every export is recorded in the [audit log](../manage/audit-log.md).

## Related pages

- See [Explore data](explore-data.md) to filter, draw, and query datasets.
- See [Compare data](compare-data.md) to see what changed between two snapshots.
- See [Check your data](../build/checks.md) to add checks to a dataset.
- See [Members and roles](../manage/members.md) to decide who can see rows.
