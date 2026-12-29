---
title: "Connections"
description: "The fields of every connection type: buckets, databases, warehouses, Iceberg catalogs, and folders."
---

A connection has a type and the fields of that type.
On the server, you enter the fields in the Studio under **Settings** > **Connections**. On a laptop, you write them in `connections.yaml`. See [Connections](../manage/connections.md).

The fields marked as secret are stored encrypted on the server and are never shown again. In `connections.yaml`, write a secret as `env:NAME` to read it from the environment variable `NAME`.

The `path` of a dataset is relative to the root of its connection and must stay inside it. A path that starts with `/` or contains `..` is an error.

## Types that need Python

The engine speaks to buckets, folders, MySQL, PostgreSQL, and SQLite itself. For the following, it starts a Python process with a driver from the [Python environment](../concepts/projects.md#the-python-environment) of the project:

| Type | Extra of `datenstrecke` | Driver |
| --- | --- | --- |
| [`sqlserver`](#sqlserver) | `sqlserver` | `pymssql` |
| [`oracle`](#oracle) | `oracle` | `oracledb` |
| [`snowflake`](#snowflake) | `snowflake` | `adbc-driver-snowflake` |
| [`bigquery`](#bigquery) | `bigquery` | `google-cloud-bigquery[bqstorage]` |
| [`databricks`](#databricks) | `databricks` | `databricks-sql-connector[pyarrow]` |
| [`iceberg`](#iceberg) | `lakes` | `polars[iceberg]` |
| A bucket or a folder, for files in the [format](file-formats.md) `delta`, `iceberg`, or `lance` | `lakes` | `deltalake`, `polars[iceberg]` |

The extra `databases` stands for the first five. New projects have the extras `databases` and `lakes`.
To add one to a project, run a command such as `uv add "datenstrecke[snowflake]"`. If a driver is missing, the error names the package.

## Credentials of the machine

If you leave out the credentials of a bucket, the engine looks for them on the machine that it runs on:

- In environment variables, such as `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_REGION`
- In the metadata service of the cloud, such as the role of the machine

On the server, the types that need Python see only the metadata service, because the Python processes of projects don't get the environment variables of the server.

## s3

Amazon S3, or any store that speaks its protocol.

```yaml title="connections.yaml"
lake:
  type: s3
  bucket: acme-lake/raw
  region: eu-central-1
  access_key_id: env:AWS_ACCESS_KEY_ID
  secret_access_key: env:AWS_SECRET_ACCESS_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `bucket` | No | Required. The bucket, with an optional prefix such as `lake/raw`. |
| `region` | No | The region of the bucket. Required if it isn't `us-east-1`, unless the machine has it in `AWS_REGION`. |
| `endpoint_url` | No | The address of the store. Only for stores other than AWS. |
| `access_key_id` | No | The access key. Empty uses the [credentials of the machine](#credentials-of-the-machine). |
| `secret_access_key` | Yes | The secret key that belongs to the access key. |

## gcs

Google Cloud Storage.

| Field | Secret | Description |
| --- | --- | --- |
| `bucket` | No | Required. The bucket, with an optional prefix. |
| `service_account_key` | Yes | The JSON key of a service account. Empty uses the credentials of the machine. |

## azure

Azure Blob Storage and Azure Data Lake Storage.

| Field | Secret | Description |
| --- | --- | --- |
| `container` | No | Required. The container, with an optional prefix. |
| `account_name` | No | Required. The name of the storage account. |
| `account_key` | Yes | The key of the storage account. Empty uses the credentials of the machine. |

## Databases

A dataset is read from a database with `table` or `query`, and a transform writes one with `table`. A table name has up to three parts, such as `schema.table`.

A build reads all rows and columns of the table or the query into memory. To read less, use a `query` with a filter and the columns that you need. It runs in the database:

```yaml
datasets:
  orders:
    connection: shop
    query: SELECT id, customer_id, amount FROM orders WHERE created_at >= ${params.train_start}
```

### mysql

MySQL, MariaDB, or a service that speaks their protocol.

```yaml title="connections.yaml"
shop:
  type: mysql
  host: db.example.com
  database: shop
  user: reader
  password: env:SHOP_PASSWORD
  encryption: verified
```

| Field | Secret | Description |
| --- | --- | --- |
| `host` | No | Required. The address of the server. |
| `port` | No | The port. The default is `3306`. |
| `database` | No | Required. The database. |
| `user` | No | Required. The user. |
| `password` | Yes | The password of the user. |
| `encryption` | No | `preferred` encrypts when the server can, and is the default. `required` always encrypts. `verified` also checks the certificate of the server. |

### sqlserver

Microsoft SQL Server, or Azure SQL.

| Field | Secret | Description |
| --- | --- | --- |
| `host` | No | Required. The address of the server, such as `server.database.windows.net`. |
| `port` | No | The port. The default is `1433`. |
| `database` | No | Required. The database. |
| `user` | No | Required. The user. |
| `password` | Yes | The password of the user. |
| `encryption` | No | `preferred` encrypts when the server can, and is the default. `required` always encrypts. The certificate of the server is not checked. |

### oracle

Oracle Database. The driver needs no client of Oracle.

| Field | Secret | Description |
| --- | --- | --- |
| `host` | No | Required. The address of the server. |
| `port` | No | The port. The default is `1521`. |
| `service_name` | No | Required. The service of the database, such as `FREEPDB1`. |
| `user` | No | Required. The user. |
| `password` | Yes | The password of the user. |
| `encryption` | No | `none` is the default. `verified` uses TLS and checks the certificate of the server. |

### snowflake

```yaml title="connections.yaml"
sales:
  type: snowflake
  account: myorg-account123
  database: ANALYTICS
  warehouse: LOADING
  user: DATENSTRECKE
  private_key: env:SNOWFLAKE_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `account` | No | Required. The account identifier, such as `myorg-account123`. |
| `database` | No | Required. The database. |
| `warehouse` | No | The warehouse that runs the queries. Empty uses the default of the user. |
| `role` | No | The role. Empty uses the default of the user. |
| `user` | No | Required. The user. |
| `password` | Yes | A password, or a programmatic access token. |
| `private_key` | Yes | In the place of a password: the private key of the user, in PEM format (PKCS 8). |
| `private_key_passphrase` | Yes | Only for a private key that is encrypted. |

### bigquery

| Field | Secret | Description |
| --- | --- | --- |
| `project` | No | Required. The project that runs and pays for the queries. A table that names no other project is in it. |
| `location` | No | The location of the queries, such as `EU`. Empty takes the one of the tables that are read. |
| `service_account_key` | Yes | The JSON key of a service account. Empty uses the credentials of the machine. |

A table name needs its dataset, as in `sales.orders`. A table of another project has three parts, such as `bigquery-public-data.samples.shakespeare`.
Rows are written with a load job, so a table changes only when all of them have arrived.

### databricks

The tables of Unity Catalog, through a SQL warehouse.

```yaml title="connections.yaml"
gold:
  type: databricks
  host: dbc-a1b2345c-d6e7.cloud.databricks.com
  http_path: /sql/1.0/warehouses/a1b234c567d8e9fa
  catalog: main
  token: env:DATABRICKS_TOKEN
  volume: main.default.staging
```

| Field | Secret | Description |
| --- | --- | --- |
| `host` | No | Required. The address of the workspace, without `https://`. |
| `http_path` | No | Required. The HTTP path of the SQL warehouse, from its connection details. |
| `catalog` | No | Required. The catalog of the tables that name no other one. |
| `token` | Yes | An access token of a user or a service principal. |
| `volume` | No | Only to write: a volume of Unity Catalog, such as `main.default.staging`. |

To write a table, the rows are uploaded to the volume as a file, copied into the table, and the file is removed. The user needs the right to write files to the volume.

### database

PostgreSQL or SQLite. Every other database has a type of its own.

```yaml title="connections.yaml"
crm:
  type: database
  url: postgresql://reader@db.example.com:5432/crm
  password: env:CRM_PASSWORD
```

| Field | Secret | Description |
| --- | --- | --- |
| `url` | No | Required. The address of the database, such as `postgresql://user@host:5432/name`, without the password. It starts with `postgresql:` or `sqlite:`. |
| `password` | Yes | The password of the user. |

The address of a SQLite file is `sqlite:///` and its path. In `connections.yaml`, a relative path starts at the project folder.

### What a database can't hold

| Database | What changes |
| --- | --- |
| PostgreSQL, SQLite, MySQL, SQL Server, Oracle | `NaN` becomes an empty value. A column with lists or structs is an error. |
| SQLite | `true` and `false` are read back as `1` and `0`. Dates and points in time are stored as text. |
| MySQL | A point in time loses its time zone and is written in UTC. |
| Oracle | A date is read back as midnight of its day. An empty text and empty bytes become empty values. |
| Oracle, Snowflake | A name in lower case is written in upper case, so that it needs no quotes in SQL. It's read back in upper case. |

MySQL and Oracle can't undo a change to a table. If replacing a table fails halfway there, it stays empty until the next build writes it.

## iceberg

The tables of an Apache Iceberg catalog: any catalog with a REST interface, such as Polaris, Lakekeeper, Nessie, or Unity Catalog, and AWS Glue and Amazon S3 Tables.

```yaml title="connections.yaml"
lakehouse:
  type: iceberg
  uri: https://polaris.example.com/api/catalog
  warehouse: analytics
  credential: env:POLARIS_CREDENTIAL
  scope: PRINCIPAL_ROLE:ALL
```

| Field | Secret | Description |
| --- | --- | --- |
| `uri` | No | Required. The address of the catalog. |
| `warehouse` | No | The warehouse in the catalog. |
| `credential` | Yes | The ID and the secret of a client, as `ID:SECRET`. |
| `token` | Yes | A bearer token, in the place of a credential. |
| `scope` | No | What the credential asks for, such as `PRINCIPAL_ROLE:ALL` for Polaris. |
| `token_url` | No | Where the credential gets its token. Empty asks the catalog. |
| `region` | No | The region of the bucket. |
| `endpoint_url` | No | The address of the store. Only for stores other than AWS. |
| `access_key_id` | No | The access key of the bucket. Empty uses the credentials of the machine. |
| `secret_access_key` | Yes | The secret key that belongs to the access key. |

Most catalogs hand out access to their storage, and the last four fields stay empty. Fill them in for a catalog that doesn't.

A dataset names a table as `namespace.name`:

```yaml
datasets:
  orders:
    connection: lakehouse
    table: shop.orders
```

- **Changes:** the catalog knows when a table changed. The dataset is stale only then, and `refresh` has no effect.
- **Writing:** all modes work: `replace`, `append`, and `merge`. A table that doesn't exist is created, with its namespace. `replace` keeps the history of the table, and gives it the columns of the new rows.
- **Older snapshots:** to read one, set `options: {snapshot_id: ID}`.

**AWS:** for the catalog of AWS Glue, the `uri` is `https://glue.REGION.amazonaws.com/iceberg` and the `warehouse` is the ID of your account. For S3 Tables, the `uri` is `https://s3tables.REGION.amazonaws.com/iceberg` and the `warehouse` is the ARN of the table bucket. Requests to both are signed, which needs the package `boto3` in the Python environment of the project.

## local

A folder that the server or your machine can see.

| Field | Secret | Description |
| --- | --- | --- |
| `root` | No | Required. The folder. |

On the server, the root is relative to the data folder of the project and can't leave it. In `connections.yaml`, the root is relative to the project folder.

## The project connection

Every project has a connection named `project` that needs no setup.
On the server, it holds the files that you upload. On a laptop, it's the `data` folder of the project.

## Related pages

- See [Connections](../manage/connections.md) to add a connection in the Studio.
- See [File formats](file-formats.md) for what a file connection reads and writes.
- See the [dataset reference](datasets.md#external-datasets) for how a dataset uses a connection.
