---
title: "Connections"
description: "Connect a project to buckets, SharePoint, servers, Google Sheets, HubSpot, web services, databases, warehouses, and Iceberg catalogs. A dataset uses a connection by name, and each name leads somewhere else in prod and on branches."
---

A connection is a name for a place where data lives: a bucket, a web service, a database, a warehouse, an Iceberg catalog, or a folder.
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
1. Click **Save and test**. If the test fails, the connection is saved all the same, and the dialog says what is wrong. To save without a test, click **Save**.

![The Add a connection dialog with the name raw_events and the first fields of an Amazon S3 binding for prod: type, bucket, region, and endpoint](../images/connection-add.png)

The connection is stored on the server and works at once, without a commit and without publishing.

To check a binding later, click the **Actions** button of the connection, and then click **Test in prod** or **Test in dev**. The **dev** binding is the one for branches.

## Connection types

| Type in the Studio | Type in files | Reads and writes |
| --- | --- | --- |
| **Amazon S3 or compatible** | `s3` | Files in a bucket of Amazon S3 or of a store that speaks its protocol. |
| **Google Cloud Storage** | `gcs` | Files in a bucket. |
| **Azure Blob Storage** | `azure` | Files in a container of Blob Storage or Data Lake Storage. |
| **SharePoint or OneDrive** | `sharepoint` | Files in a document library of SharePoint, or in OneDrive for work or school. |
| **Nextcloud or WebDAV** | `webdav` | Files in Nextcloud, ownCloud, or on another server that speaks WebDAV. |
| **SFTP server** | `sftp` | Files on a server that is reached over SSH. |
| **Google Sheets** | `google_sheets` | The tabs of a spreadsheet. |
| **HubSpot** | `hubspot` | Contacts, companies, deals, and other objects of the CRM. It only reads. |
| **REST API or files on the web** | `rest` | The answers of a web service in JSON or CSV, and files that have an address. It only reads. |
| **MySQL or MariaDB** | `mysql` | Tables and queries. |
| **Microsoft SQL Server** | `sqlserver` | Tables and queries of SQL Server or Azure SQL. |
| **Oracle Database** | `oracle` | Tables and queries. |
| **PostgreSQL, SQLite or another** | `database` | Tables and queries of a database that Polars has a driver for. |
| **Snowflake** | `snowflake` | Tables and queries. |
| **Google BigQuery** | `bigquery` | Tables and queries. |
| **Databricks** | `databricks` | Tables and queries of a SQL warehouse. |
| **Apache Iceberg catalog** | `iceberg` | The tables of a catalog. |
| **Folder on the server** | `local` | Files in the data folder of the project on the server. |

For the fields of each type, see the [connection reference](../reference/connections.md).

SharePoint, Google Sheets, and HubSpot let nobody in without a key that you make there first. The reference has the steps, with the smallest permissions that are enough:

- [Let an app into SharePoint](../reference/connections.md#let-an-app-into-sharepoint)
- [Let a service account into a spreadsheet](../reference/connections.md#let-a-service-account-into-a-spreadsheet)
- [Get a service key of HubSpot](../reference/connections.md#get-a-service-key-of-hubspot)

If a database is in a private network, enter an **SSH server** in its connection. The builds then reach it [through that server](../reference/connections.md#behind-an-ssh-server).

## Use a connection in a flow

A dataset with a `connection` is external. Besides the connection, it names a `path`, a `table`, a `query`, or a `request`. In Google Sheets, a table is a tab, and in HubSpot an object such as `contacts`:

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

## Read from a web service

A dataset of a `rest` connection says what to ask the service for. In the Studio, you find that out step by step:

1. On the canvas, add a dataset, and choose the connection. The form then asks for an address in the place of a file.
1. Enter the **Address**, which is what comes after the address of the connection, and the **Parameters** that the service needs. Both can use `${params.NAME}` and `${run.date}`.
1. If the service wants a body, as a search or GraphQL often does, set **Method** to **POST** and enter the **Body**. The connection has to [allow that](../reference/datasets.md#requests-with-a-body), and only a build sends it. If the request changes nothing in the service, turn on **It only reads**. Then a build tries again after an error.
1. Click **Try it**. The Studio sends one request and shows the answer, with its status and how long it took. Nothing is stored.
1. If the rows aren't the whole answer, click the list that holds them under **Lists in the answer**.
1. If the service hands out its rows in parts, choose under **Next page** how to go on, and click **Try it** again. It says how the next page would be asked for.

![The form of a dataset that reads from a web service: the connection, the address, two parameters, and the answer to Try it, with its status, the lists in it, and its text](../images/web-service.png)

```yaml title="flows/sources.yaml"
datasets:
  trips:
    connection: city
    request:
      path: trips
      params: {since: "${run.date}", per_page: 100}
      rows: data.items
      pages: {type: cursor, cursor: meta.next, param: after}
    refresh: 1h
```

A service often counts or limits how much you ask, so datenstrecke asks as little as it can:

- A build asks for all pages once and keeps them as a snapshot. With `refresh: 1h`, builds within an hour of each other share it.
- Until there is a snapshot, a check asks for the first page, and a preview for up to 10. After that, both use the snapshot, as long as the request stays the same.

On a day without rows, the dataset is an empty table with the columns of its last snapshot. For the first build, pin the columns with a [`schema` check](../reference/checks.md#schema).

See [Web services](../reference/datasets.md#web-services) for the fields.

## Secrets

A secret field, such as a secret access key or a password, is written once and never shown again.
The server stores it encrypted. It appears in no file, no log, and no fingerprint.
To change a secret, edit the connection and enter a new value. A secret field that you leave empty keeps its value, as long as the connection leads to the same place. After a change of the address, you have to [enter its secrets again](../reference/connections.md). Otherwise, whoever may change a connection could have a password sent to a server of their own.

If you leave the credentials of a bucket empty, the workers use the credentials of the machine that they run on, such as an instance role.

## Shared connections

An administrator of the instance can keep a connection for several projects, with its secrets in one place. To use one, open **Type** on the **prod** or the **Branches** tab, and choose it under **Kept by an administrator**. The list has only the ones that your project may use.

Your project keeps its own name for the connection, so flow files don't change. You see where it leads, but not its secrets. In `prod`, it uses what the shared connection has for `prod`, and on branches what it has for branches.

See [Shared connections](../self-hosting/shared-connections.md) for how to add one.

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
