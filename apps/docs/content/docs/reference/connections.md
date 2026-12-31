---
title: "Connections"
description: "The fields of every connection type: buckets, SharePoint, Nextcloud, SFTP servers, Google Sheets, HubSpot, web services, databases, warehouses, Iceberg catalogs, and folders."
---

A connection has a type and the fields of that type.
On the server, you enter the fields in the Studio under **Settings** > **Connections**. On a laptop, you write them in `connections.yaml`. See [Connections](../manage/connections.md).

The fields marked as secret are stored encrypted on the server and are never shown again. In `connections.yaml`, write a secret as `env:NAME` to read it from the environment variable `NAME`.

A secret belongs to the place that it was entered for. When you change where a connection leads, such as its address, a host, a port, a host key, the directory of an app, or the address of an SSH server, you have to enter its secrets again. That is so also when the change makes the way there less safe, such as another `encryption`.

The `path` of a dataset is relative to the root of its connection and must stay inside it. A path that starts with `/` or contains `..` is an error, also when the dots or the slash are written as `%2e` or `%2f`, or followed by a semicolon.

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

## sharepoint

Files in a document library of SharePoint, or in OneDrive for work or school.

```yaml title="connections.yaml"
finance:
  type: sharepoint
  site: https://contoso.sharepoint.com/sites/Finance
  library: Documents
  root: Reports/2026
  tenant: contoso.com
  client_id: 11111111-2222-3333-4444-555555555555
  client_secret: env:FINANCE_SECRET
```

| Field | Secret | Description |
| --- | --- | --- |
| `site` | No | Required. The address of the site, without the library, such as `https://contoso.sharepoint.com/sites/Finance`. |
| `library` | No | The document library, by its name or as its address has it. Empty is the one that every site has, **Documents**. |
| `root` | No | The folder, such as `Reports/2026`. Empty is the whole library. |
| `tenant` | No | Required. The directory ID of your organization, or its domain. |
| `client_id` | No | Required. The application ID of the app. |
| `client_secret` | Yes | The value of a client secret of the app. |

- **Reading:** as with [`sftp`](#sftp), the files are copied to a temporary folder first, one after the other. A preview copies only as many as it needs. A `path` can be a pattern, such as `reports/*.xlsx`. A file counts as changed when Microsoft gives its content another tag, and not when only a column of the library changes.
- **Writing:** missing folders are created. A file is replaced only when all of the new one is there, and a large one is uploaded in parts. It stays the same file, so links to it go on working, and SharePoint keeps the version before it, if the library has versions.
- **Formats:** every [file format](file-formats.md) that is a single file. Delta, Iceberg, and Lance are folders of files that change together, and don't work here.
- **OneDrive:** the `site` is the start of the address that the browser shows, such as `https://contoso-my.sharepoint.com/personal/anna_contoso_com`.
- **Patience:** when Microsoft is busy, the engine waits as long as it says, and asks up to 5 times, as with [`rest`](#rest).

A SharePoint Server of your own, and the national clouds of Microsoft, can't be reached.

### Let an app into SharePoint

datenstrecke signs in as an app, and not as a person. The app sees nothing at first, and gets access to one site only. You need an administrator of Microsoft Entra and of SharePoint.

1. In the [Microsoft Entra admin center](https://entra.microsoft.com), go to **App registrations** and select **New registration**. Enter a name, choose **Accounts in this organizational directory only**, leave the redirect URI empty, and select **Register**.
1. On the **Overview** page of the app, copy the **Application (client) ID** into `client_id`, and the **Directory (tenant) ID** into `tenant`.
1. Under **API permissions**, select **Add a permission** > **Microsoft Graph** > **Application permissions**, and add `Sites.Selected`. Then select **Grant admin consent**. By itself, this permission opens no site.
1. Under **Certificates & secrets** > **Client secrets**, select **New client secret**. Copy its **Value** at once into `client_secret`, because it's shown only now. Note when it runs out: after that, the connection needs a new one.
1. Give the app access to the site. Microsoft has no page for it, so an administrator sends two requests, for example in the [Graph Explorer](https://developer.microsoft.com/graph/graph-explorer) with the permission `Sites.FullControl.All`. The administrator has to be a member of the site. The first request answers with the `id` of the site:

    ```http
    GET https://graph.microsoft.com/v1.0/sites/contoso.sharepoint.com:/sites/Finance
    ```

    The second request lets the app in. The role `read` is enough to read. To write files, use `write`:

    ```http
    POST https://graph.microsoft.com/v1.0/sites/SITE_ID/permissions
    Content-Type: application/json

    {
      "roles": ["read"],
      "grantedToIdentities": [
        {"application": {"id": "CLIENT_ID", "displayName": "datenstrecke"}}
      ]
    }
    ```

1. Test the connection in the Studio.

The permissions `Sites.Read.All` and `Sites.ReadWrite.All` work as well, and need no fifth step. But they open every site of the organization to the app.

## webdav

Files in Nextcloud, ownCloud, or on another server that speaks WebDAV.

```yaml title="connections.yaml"
cloud:
  type: webdav
  url: https://cloud.example.com/remote.php/dav/files/etl
  root: Finance/Exports
  user: etl
  password: env:CLOUD_PASSWORD
```

| Field | Secret | Description |
| --- | --- | --- |
| `url` | No | Required. The WebDAV address. |
| `root` | No | The folder, such as `Finance/Exports`. Empty is everything at the address. |
| `user` | No | The user. |
| `password` | Yes | The password of the user. In Nextcloud, an app password. |
| `timeout` | No | How many seconds the server may take for the next piece of an answer. The default is `60`. |

- **The address:** in Nextcloud, open **Files**, and then the settings at the bottom left. Under **WebDAV**, copy the address. It ends in the name of the user. On another server, ask its operator.
- **The password:** in Nextcloud, go to **Settings** > **Security**, and create a password under **Devices & sessions**. An account with a second factor needs one, and you can take it back without changing the password of the account.
- **Reading:** as with [`sftp`](#sftp), the files are copied to a temporary folder first, one after the other. A preview copies only as many as it needs. A file counts as changed when the server gives it another ETag, another time, or another size.
- **Writing:** a file is uploaded under its own name, and missing folders are created. Nextcloud puts a file in its place when all of it has arrived. Because it stays the same file there, links that somebody has shared go on working, and its versions are kept.
- **Formats:** every [file format](file-formats.md) that is a single file. Delta, Iceberg, and Lance are folders of files that change together, and don't work here.

The connection doesn't follow a redirect to another address, so that nobody else gets the password. The error names the address to enter instead.

## google_sheets

A spreadsheet in Google Sheets. Each of its tabs is a table.

```yaml title="connections.yaml"
planning:
  type: google_sheets
  spreadsheet: https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit
  service_account_key: env:PLANNING_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `spreadsheet` | No | Required. The link that the browser shows for the spreadsheet, or the ID that is in it. |
| `service_account_key` | Yes | The JSON key of a service account: all of the file. |

A dataset names a tab as its `table`:

```yaml
datasets:
  budget:
    connection: planning
    table: Budget 2026
    refresh: 1h
```

- **Columns:** the first row holds their names. Every column with values needs a name of its own. An empty name or one that is there twice is an error that says which column it is.
- **Types:** they follow from the values, and not from how the spreadsheet shows them, so `€1,200.00` is the number `1200`. Dates, times, and points in time are read as such, without a time zone. A column with mixed values becomes a text, as the spreadsheet shows it.
- **Empty values:** an empty cell has no value, and neither has a formula with an error such as `#N/A`. A row without any value is left out.
- **Changes:** nobody tells when a spreadsheet has changed, so [`refresh`](datasets.md#read-from-a-connection) decides when it's read again. Google allows 60 requests a minute to each service account, and reading a tab takes two. After a build, checks and previews therefore use the snapshot.
- **Writing:** `replace` and `append` work, and `merge` doesn't. A tab that isn't there is created.
    - `replace` empties the whole tab, also of what somebody has typed beside the table. Colours and widths stay, but not the number formats. A table with more than 50,000 cells is written in several requests. If one of them fails, the tab holds only a part of the rows until the next build.
    - `append` adds the rows below the others, in the columns that have their names. Either all of them are added or none.
    - A text stays a text, also when it starts with `=`. A whole number with more than 15 digits is written as a text, because a cell would round it. A point in time is written in UTC. A column with lists, structs, durations, or bytes is an error.

The type needs the package `google-auth`. New projects have it. In an older project, an error names it: add it to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

### Let a service account into a spreadsheet

A service account is a Google account for programs. It sees only what somebody shares with it.

1. In the [Google Cloud console](https://console.cloud.google.com), choose a project or create one. It costs nothing.
1. Go to **APIs & Services** > **Library**, search for **Google Sheets API**, and click **Enable**.
1. Go to **IAM & Admin** > **Service Accounts**, and click **Create service account**. Enter a name, and click **Done**. It needs no role in the project.
1. Click the email address of the account, and then **Keys** > **Add key** > **Create new key**. Choose **JSON**, and click **Create**. The browser downloads the file.
1. Copy all of the file into the field `service_account_key`, and then delete the file.
1. In Google Sheets, open the spreadsheet, and click **Share**. Enter the email address of the account, which is also the `client_email` in the file, such as `etl@acme.iam.gserviceaccount.com`. To read, choose **Viewer**. To write, choose **Editor**.

If **Create new key** is refused, your organization doesn't allow keys. That is the default of an organization made since May 2024. An administrator can make an exception for the project, from the constraint `iam.disableServiceAccountKeyCreation`.

datenstrecke only asks for the right to read, until a transform writes to the spreadsheet.

## hubspot

The records of a HubSpot account, such as its contacts and deals. They can only be read.

```yaml title="connections.yaml"
crm:
  type: hubspot
  token: env:HUBSPOT_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `token` | Yes | A service key, or the access token of a private app. |

A dataset names an object as its `table`: `contacts`, `companies`, `deals`, `tickets`, `products`, or `line_items`.

```yaml
datasets:
  deals:
    connection: crm
    table: deals
    refresh: 1d
```

- **Custom objects** have their full name as their `table`, such as `p1234_cars`. The number is the ID of the account. If you don't know a name, enter any: the error lists the ones that there are. Every other object works by the ID of its type, such as `0-136` for leads.
- **Columns:** the `id` of the record, and every property under its internal name, such as `hs_lead_status`. Properties that HubSpot holds as sensitive are left out, and so are the associations between records.
- **Types:** they come from HubSpot: numbers, dates, points in time in UTC, and `true` or `false`. Everything else is a text. Several choices in one property are parted by a semicolon. A value that doesn't fit its type is empty.
- **Requests:** 100 records take one request, or two when the object has very many properties. When HubSpot has had too many of them, the engine waits and asks up to 5 times. All apps of an account share a limit for each day, which starts at 250,000 requests.
- **Changes:** nobody tells what has changed, so [`refresh`](datasets.md#read-from-a-connection) decides when all of it is read again. After a build, checks and previews use the snapshot. A check before the first build asks only for the first page.
- **A new key** counts as another account, because nothing else tells two of them apart. After it was changed, a dataset with `refresh: never` is read once more.

### Get a service key of HubSpot

You need to be a super admin, or have access to the developer tools.

1. In HubSpot, go to **Development**, and then **Keys** > **Service keys**.
1. Click **Create service key**, and enter a name.
1. Click **Add new scope**, and choose only the scopes for the objects that you read:

    | Object | Scope |
    | --- | --- |
    | `contacts` | `crm.objects.contacts.read` |
    | `companies` | `crm.objects.companies.read` |
    | `deals` | `crm.objects.deals.read` |
    | `tickets` | `crm.objects.tickets.read` |
    | `products` | `crm.objects.products.read` |
    | `line_items` | `crm.objects.line_items.read` |
    | Custom objects | `crm.objects.custom.read` |

1. Click **Create**, and confirm.
1. Click the name of the key, then **Show** and **Copy**, and enter it as `token`.

Since October 2026, HubSpot makes no new private apps. The access token of one that you already have still works, with the same scopes.

When you turn on the automatic rotation of the key, enter the new one here before the old one ends.

## rest

A web service that answers with JSON or CSV, or files that have an address. It's read with GET or POST requests, and can't be written to.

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
| `sign_in` | No | How the service knows you: `none`, `header`, `query`, `bearer`, `basic`, or `oauth`. The default is `none`. |
| `key_name` | No | For `header` and `query`: the header or the parameter that takes the key, such as `X-API-Key`. |
| `key` | Yes | For `header` and `query`: the key. |
| `token` | Yes | For `bearer`: the token. |
| `user` | No | For `basic`: the user. |
| `password` | Yes | For `basic`: the password. |
| `token_url` | No | For `oauth`: the address that hands out tokens. See [Sign in with OAuth](#sign-in-with-oauth). |
| `client_id` | No | For `oauth`: the ID that the service gave to this client. |
| `client_secret` | Yes | For `oauth`: the secret that belongs to the ID. |
| `scope` | No | For `oauth`: what the token is for. Several are parted by a space. |
| `headers` | No | More headers for every request, such as `{Accept-Language: de}`. They aren't secret. |
| `allow_post` | No | Whether builds may send a `POST` with this sign-in. It can change something in the service. The default is `false`. See [Requests with a body](datasets.md#requests-with-a-body). |
| `timeout` | No | How many seconds one answer may take. The default is `60`. |

A dataset says what to ask for in its field `request`. See [Web services](datasets.md#web-services).

- **Secrets:** the sign-in is in no log, no error, and no address that is shown, also when the service repeats it in its answer. Another host that the service leads to doesn't get it.
- **Patience:** when the service is busy (429, 500, 502, 503, or 504) or can't be reached, the engine asks up to 5 times. It waits as long as the header `Retry-After` says, but gives up at once if that is more than 2 minutes. A POST is [sent only once](datasets.md#requests-with-a-body), unless the dataset says that it only reads.
- **Testing:** a test asks for the `url` itself. It fails when nobody answers or the sign-in is refused. That there is nothing at this address is no error.

### Sign in with OAuth

With `sign_in: oauth`, the engine asks the service for a token and sends it with every request. It uses OAuth 2.0 with client credentials, the way for programs that work without a person.

```yaml title="connections.yaml"
billing:
  type: rest
  url: https://api.example.com/v2
  sign_in: oauth
  token_url: https://login.example.com/oauth/token
  client_id: datenstrecke
  client_secret: env:BILLING_SECRET
  scope: invoices.read
```

- The ID and the secret go to the `token_url` in the header, and in the form if the service refuses that. A redirect isn't followed.
- One token serves all requests of a step. A new one is asked for before it runs out, or when the service takes it back.
- A token is only kept in memory. Like the secret, it's in no log and no error.

A sign-in with a browser, where a person agrees, isn't possible.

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

### Behind an SSH server

A database in a private network can often be reached only through an SSH server, also called a bastion or a jump host. The types `mysql`, `sqlserver`, `oracle`, and `database` have these fields for it, besides their own:

```yaml title="connections.yaml"
crm:
  type: database
  url: postgresql://reader@db.internal:5432/crm
  password: env:CRM_PASSWORD
  ssh_host: bastion.example.com
  ssh_user: etl
  ssh_host_key: SHA256:Zn0Qk3mPq8vVJw0qC2mX6bq9mQZf4y1hN7tKcR5sWuE
  ssh_private_key: env:BASTION_KEY
```

| Field | Secret | Description |
| --- | --- | --- |
| `ssh_host` | No | The address of the SSH server. Without it, the database is reached directly. |
| `ssh_port` | No | The port. The default is `22`. |
| `ssh_user` | No | Required with an SSH server. The user there. |
| `ssh_host_key` | No | The key of the SSH server. Without the right one, the server is refused before a password is sent. A test shows it. See [The host key](#the-host-key). |
| `ssh_password` | Yes | The password of the user on the SSH server. |
| `ssh_private_key` | Yes | In the place of a password: a private key in PEM format, of the kind Ed25519, ECDSA, or RSA. |
| `ssh_private_key_passphrase` | Yes | Only for a private key that is encrypted. |

- The host and the port of the database are the ones that the SSH server sees, such as `db.internal`, or `localhost` for a database on the SSH server itself.
- The tunnel is opened when a step, a test, a check, or a preview needs the database, and it's closed when that is over, also after an error or a cancel. While it's open, programs on the same worker can reach the address of the database through it. They still need its password.
- `encryption: verified` of `mysql` and `sslmode=verify-full` in the address of PostgreSQL still check the certificate of the database. The driver of `oracle` can't do that through a tunnel.
- SQLite is a file, and a warehouse such as Snowflake has a public address, so they have no such fields.

It needs the package `paramiko`, like [`sftp`](#sftp).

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
| `url` | No | Required. The address of the database, such as `postgresql://user@host:5432/name`. Everybody who sees the connection sees it, so the server refuses one with a password in it. |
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
