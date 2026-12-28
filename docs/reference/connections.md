---
title: "Connections"
description: "The fields of every connection type: buckets, SFTP servers, web services, databases, warehouses, Iceberg catalogs, and folders."
---

A connection has a type and the fields of that type.
On the server, you enter the fields in the Studio under **Settings** > **Connections**. On a laptop, you write them in `connections.yaml`. See [Connections](../manage/connections.md).

The fields marked as secret are stored encrypted on the server and are never shown again. In `connections.yaml`, write a secret as `env:NAME` to read it from the environment variable `NAME`.

The `path` of a dataset is relative to the root of its connection and must stay inside it. A path that starts with `/` or contains `..` is an error.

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
| `region` | No | The region of the bucket. |
| `endpoint_url` | No | The address of the store. Only for stores other than AWS. |
| `access_key_id` | No | The access key. Empty uses the credentials of the machine. |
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

The types `s3`, `gcs`, and `azure` need the packages `s3fs`, `gcsfs`, and `adlfs`. New projects have all of them. In an older project, an error names the package that is missing: add it to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

## sftp

Files on a server that is reached over SSH.

```yaml title="connections.yaml"
partner:
  type: sftp
  host: sftp.example.com
  host_key: SHA256:Zn0Qk3mPq8vVJw0qC2mX6bq9mQZf4y1hN7tKcR5sWuE
  root: /exports
  user: acme
  private_key: env:PARTNER_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `host` | No | Required. The address of the server. |
| `port` | No | The port. The default is `22`. |
| `host_key` | No | The host key of the server. See [The host key](#the-host-key). |
| `root` | No | The folder, such as `/exports`. Empty is the folder that the server opens for the user. |
| `user` | No | Required. The user. |
| `password` | Yes | The password of the user. |
| `private_key` | Yes | In the place of a password: a private key in PEM format, of the kind Ed25519, ECDSA, or RSA. |
| `private_key_passphrase` | Yes | Only for a private key that is encrypted. |

Without a password and a private key, the keys of the machine are tried.

- **Reading:** the files are copied to a temporary folder first, one after the other. A preview copies only as many as it needs. To read a file only once per build, set `stored: true` on the dataset.
- **Writing:** a file gets its name only when all of it is there. Until then, it ends in `.part`.
- **Formats:** every [file format](file-formats.md) that is a single file. Delta, Iceberg, and Lance are folders of files that change together, and don't work here.

The type needs the package `paramiko`. New projects have it. In an older project, add it to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

### The host key

The host key proves that the server is the one that you mean. A server whose key isn't in the connection is refused, before a password is sent.

1. Leave `host_key` empty, save the connection, and test it. The error names the key that the server shows, such as `SHA256:Zn0Qk3mPq8vVJw0qC2mX6bq9mQZf4y1hN7tKcR5sWuE`.
1. Compare it with the one that the operator of the server gives you, on another way than this connection.
1. Enter it as `host_key`.

Instead of the fingerprint, you can enter the key itself, or the lines that `ssh-keyscan sftp.example.com` prints.

## rest

A web service that answers with JSON or CSV, or files that have an address. It's read with GET requests, and can't be written to.

```yaml title="connections.yaml"
city:
  type: rest
  url: https://api.example.com/v2
  sign_in: header
  key_name: X-API-Key
  key: env:CITY_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `url` | No | Required. What every address starts with. It can also be the address of one file. |
| `sign_in` | No | How the service knows you: `none`, `header`, `query`, `bearer`, or `basic`. The default is `none`. |
| `key_name` | No | For `header` and `query`: the header or the parameter that takes the key, such as `X-API-Key`. |
| `key` | Yes | For `header` and `query`: the key. |
| `token` | Yes | For `bearer`: the token. |
| `user` | No | For `basic`: the user. |
| `password` | Yes | For `basic`: the password. |
| `headers` | No | More headers for every request, such as `{Accept-Language: de}`. They aren't secret. |
| `timeout` | No | How many seconds one answer may take. The default is `60`. |

A dataset says what to ask for in its field `request`. See [Web services](datasets.md#web-services).

- **Secrets:** the sign-in is in no log, no error, and no address that is shown, also when the service repeats it in its answer. Another host that the service leads to doesn't get it.
- **Patience:** when the service is busy (429, 500, 502, 503, or 504) or can't be reached, the engine asks up to 5 times. It waits as long as the header `Retry-After` says, but gives up at once if that is more than 2 minutes.
- **Testing:** a test asks for the `url` itself. It fails when nobody answers or the sign-in is refused. That there is nothing at this address is no error.

## Databases

A dataset is read from a database with `table` or `query`, and a transform writes one with `table`. A table name has up to three parts, such as `schema.table`.
Filters and the choice of columns run in the database, so a build reads only what it needs.

Each type below needs a driver. New projects have all of them. In an older project, an error names the package that is missing: add it to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

| Type | Package |
| --- | --- |
| `mysql` | `pymysql[rsa]` |
| `sqlserver` | `pymssql` |
| `oracle` | `oracledb` |
| `snowflake` | `adbc-driver-snowflake` |
| `bigquery` | `google-cloud-bigquery[bqstorage]` |
| `databricks` | `databricks-sql-connector[pyarrow]` |
| `database` | None for PostgreSQL and SQLite |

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

PostgreSQL, SQLite, or another database that Polars has a driver for.

```yaml title="connections.yaml"
crm:
  type: database
  url: postgresql://reader@db.example.com:5432/crm
  password: env:CRM_PASSWORD
```

| Field | Secret | Description |
| --- | --- | --- |
| `url` | No | Required. The address of the database, such as `postgresql://user@host:5432/name`, without the password. |
| `password` | Yes | The password of the user. |

The address of a SQLite file is `sqlite:///` and its path. In `connections.yaml`, a relative path starts at the project folder.

The drivers for PostgreSQL and SQLite come with datenstrecke. For another database, add its driver to the [Python environment](../concepts/projects.md#the-python-environment) of the project. If a driver is missing, the error names the package.

### Merging into a table

With `mode: merge`, a row whose `keys` are in the table updates that row, and any other row is added. Columns of the table that the dataset doesn't have keep their values, and are empty in new rows. A table that doesn't exist is created.

| Type | How |
| --- | --- |
| `database` | PostgreSQL and SQLite: an update and an insert in one transaction. Any other database is an error. |
| `mysql`, `sqlserver` | An update and an insert in one transaction. |
| `oracle`, `snowflake`, `bigquery` | One `MERGE` statement. |
| `databricks` | Not possible. Use `replace` or `append`. |

The new rows go into a temporary table first. If the merge fails, the table stays as it was. In BigQuery, the temporary table stands beside the other one, so the account needs the right to create tables there.

Each row needs a key of its own. An empty key, or two rows with the same key, is an error.

### What a database can't hold

| Database | What changes |
| --- | --- |
| MySQL, SQL Server, Oracle | `NaN` becomes an empty value. A column with lists or structs is an error. |
| MySQL | `true` and `false` are read back as `1` and `0`. A point in time loses its time zone and is written in UTC. |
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

A folder that the workers can see.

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
