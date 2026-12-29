---
title: "Connections"
description: "Connect a project to buckets, databases, warehouses, and Iceberg catalogs. A dataset uses a connection by name, and each name leads somewhere else in prod and on branches."
---

A connection is a name for a place where data lives: a bucket, a database, a warehouse, an Iceberg catalog, or a folder.
A dataset that lives outside the store of datenstrecke names its connection, and flow files refer to a connection by its name only. Where the name leads, and with which credentials, is stored on the server and can differ between `prod` and the branches.

![The Connections settings page with the connections lake and warehouse, their bindings for prod and for branches, and the datasets that use them](../images/connections.png)

## Bindings

Each connection has up to two bindings:

| Binding | Used by |
| --- | --- |
| **prod** | Builds of the `prod` environment. |
| **Branches** | Builds of every other environment. |

In the churn example, the `warehouse` connection writes to `warehouse/prod` in `prod` and to `warehouse/dev` on branches, so a build on a branch never overwrites the published scores.

If a dataset is read from a connection that has no binding for the environment of a build, the check fails and names the connection.
If a transform writes a dataset to such a connection, the check warns, and the build fails when it gets to that dataset.

## Add a connection

1. Go to **Settings** > **Connections**.
1. Click **Add connection**.
1. Enter a name. Flow files use this name in the `connection` field of datasets.
1. On the **prod** tab, choose a type and fill in its fields.
1. On the **Branches** tab, do the same for the branches. To leave an environment without a binding, click **Remove this binding**.
1. Click **Save**.

![The Add a connection dialog with the name raw_events and the first fields of an Amazon S3 binding for prod: type, bucket, region, and endpoint](../images/connection-add.png)

The connection is stored on the server and works at once, without a commit and without publishing.

To check a binding, click the **Actions** button of the connection, and then click **Test in prod** or **Test in dev**. The **dev** binding is the one for branches.

## Connection types

| Type in the Studio | Type in files | Reads and writes |
| --- | --- | --- |
| **Amazon S3 or compatible** | `s3` | Files in a bucket of Amazon S3 or of a store that speaks its protocol. |
| **Google Cloud Storage** | `gcs` | Files in a bucket. |
| **Azure Blob Storage** | `azure` | Files in a container of Blob Storage or Data Lake Storage. |
| **MySQL or MariaDB** | `mysql` | Tables and queries. |
| **Microsoft SQL Server** | `sqlserver` | Tables and queries of SQL Server or Azure SQL. |
| **Oracle Database** | `oracle` | Tables and queries. |
| **PostgreSQL, SQLite or another** | `database` | Tables and queries of PostgreSQL or SQLite. Other databases have a type of their own. |
| **Snowflake** | `snowflake` | Tables and queries. |
| **Google BigQuery** | `bigquery` | Tables and queries. |
| **Databricks** | `databricks` | Tables and queries of a SQL warehouse. |
| **Apache Iceberg catalog** | `iceberg` | The tables of a catalog. |
| **Folder on the server** | `local` | Files in the data folder of the project on the server. |

For the fields of each type, see the [connection reference](../reference/connections.md).

## Use a connection in a flow

A dataset with a `connection` is external. Besides the connection, it names a `path`, a `table`, or a `query`:

```yaml title="flows/model.yaml"
datasets:
  customers:
    connection: lake
    path: crm/customers.parquet

  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet

transforms:
  score_customers:
    type: predict
    inputs: {model: churn_model, data: features_binned}
    outputs: {data: churn_scores}
```

Whether a dataset is read or written follows from the flow:

- No transform names `customers` in its `outputs`, so it's read from the `lake` connection.
- The `score_customers` transform writes `churn_scores`, so the scores are written to the `warehouse` connection. They are stored as a snapshot and checked first.

See the [dataset reference](../reference/datasets.md#external-datasets) for the fields.

## Secrets

A secret field, such as a secret access key or a password, is written once and never shown again.
The server stores it encrypted. It appears in no file, no log, and no fingerprint.
To change a secret, edit the connection and enter a new value. A secret field that you leave empty keeps its value.

If you leave the credentials of a bucket empty, the server uses the [credentials of its machine](../reference/connections.md#credentials-of-the-machine), such as an instance role.

## Uploaded files

Every project has a built-in connection named `project` for files that you upload. It's the same on every branch.

To upload a file, do one of the following:

- Drag a data file onto the canvas. The Studio uploads it and adds a dataset that reads it.
- Go to **Settings** > **Connections** and click **Upload** under **Uploaded files**.

A dataset reads an uploaded file with `connection: project` and the file name as its `path`.

## Connections on a laptop

The command line doesn't read the connections of the server. A project folder has its own in `connections.yaml`:

```yaml title="connections.yaml"
lake: {type: local, root: data/lake}
warehouse:
  type: s3
  bucket: acme-scratch/churn
  region: eu-central-1
  access_key_id: env:AWS_ACCESS_KEY_ID
  secret_access_key: env:AWS_SECRET_ACCESS_KEY
```

A value that starts with `env:` is read from the environment variable of that name, so the file holds no secret.
The root of a `local` connection is relative to the project folder. The `project` connection points to the `data` folder of the project.

## Who can do what

| To | You need |
| --- | --- |
| See connection names and settings that aren't secret | `connection:read` |
| Run builds that read or write through connections | `connection:use` |
| Create and change connections and their secrets | `connection:write` |

## Delete a connection

To delete a connection, click its **Actions** button, and then click **Delete**. The dialog names the datasets on `main` that use the connection and that fail without it.

## Related pages

- See the [connection reference](../reference/connections.md) for the fields of each type.
- See the [dataset reference](../reference/datasets.md#external-datasets) for how a dataset is read from a connection and written to one.
- See [File formats](../reference/file-formats.md) for the formats that a file connection reads and writes.
