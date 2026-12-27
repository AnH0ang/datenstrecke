Every dataset that holds rows shows up on the **Datasets** page. Use it to see what a build wrote, to find a column, and to check whether the data of an environment is current.

[![The Datasets page with one row per dataset: its flow, its state, the result of its checks, its rows, its size, and its last build](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/datasets.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/datasets.png>)

## Find a dataset

The list shows the datasets of the environment that the branch switcher names. To narrow it down, do one of the following:

- Enter a name, a part of a description, or a column name in the search field. The search also finds columns.
- Click **Stale** to see the datasets whose snapshot doesn't match their definition.
- Click **Failing checks** to see the datasets with a failed check.

The **State** column shows one of the following values:

| State | Meaning |
| --- | --- |
| **Current** | The snapshot matches the transform that writes the dataset and what it reads. |
| **Stale** | Something changed. Point to the state to see the reason. |
| **Never built** | The dataset has no snapshot in this environment. |
| **Read in place** | A dataset that is read from files. The files are scanned where they are, so there's no snapshot. |

To bring everything up to date, click **Build all**.

## Inspect a dataset

Click the name of a dataset to open its page.

[![The Overview tab of the features dataset: nine columns with type, share of nulls, distinct values, range, and a small histogram, next to the facts of the current snapshot](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/dataset-overview.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/dataset-overview.png>)

| Tab | Shows |
| --- | --- |
| **Overview** | The schema with statistics for each column: nulls, distinct values, range, and distribution. The statistics are exact and come from all rows. The tab also shows the facts of the current snapshot and the results of its checks. |
| **Data** | The first 1,000 rows of the snapshot. Click a column header to sort the rows that are shown. |
| **Checks** | The checks of the dataset with their latest results. For checks that judge single rows, **Show the rows** lists the rows that break the check. |
| **Snapshots** | The snapshots of the dataset in this environment, with fingerprint, time, rows, and size. |
| **Lineage** | The datasets that this one is made from, and the ones that are made from it. |

[![The Data tab of the features dataset, which shows the first rows of the snapshot in a table](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/dataset-data.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/dataset-data.png>)

## Do more with a dataset

The buttons at the top of the page start the following actions:

| Button | Action |
| --- | --- |
| **Open in a notebook** | Creates a notebook that loads the dataset, and opens it. See [Explore data in a notebook](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/notebooks/index.md>). |
| **Export** | Downloads the current snapshot as a Parquet file. |
| **Open in flow** | Shows the dataset on the canvas. |
| **Build** | Plans a build of this dataset. |

## Who can see what

Looking at data needs more than looking at a flow, and the scopes reflect that:

| To | You need |
| --- | --- |
| See schemas, statistics, check results, and lineage | `dataset:read` |
| See rows | `dataset:preview` |
| Download a snapshot | `dataset:export` |

The preset `viewer` role sees everything except rows. Every preview and every export is recorded in the [audit log](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/audit-log/index.md>).

## Related pages

- See [Check your data](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/checks/index.md>) to add checks to a dataset.
- See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.1.0/manage/members/index.md>) to decide who can see rows.
