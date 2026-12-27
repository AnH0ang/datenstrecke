A connection has a type and the fields of that type. On the server, you enter the fields in the Studio under **Settings** \> **Connections**. On a laptop, you write them in `connections.yaml`. See [Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/connections/index.md>).

The fields marked as secret are stored encrypted on the server and are never shown again. In `connections.yaml`, write a secret as `env:NAME` to read it from the environment variable `NAME`.

The `path` of a dataset is relative to the root of its connection and must stay inside it. A path that starts with `/` or contains `..` is an error.

## s3

Amazon S3, or any store that speaks its protocol.

connections.yaml

```yaml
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

## database

Any database that Polars has a driver for.

connections.yaml

```yaml
crm:
  type: database
  url: postgresql://reader@db.example.com:5432/crm
  password: env:CRM_PASSWORD
```

| Field | Secret | Description |
| --- | --- | --- |
| `url` | No | Required. The address of the database, such as `postgresql://user@host:5432/name`, without the password. |
| `password` | Yes | The password of the user. |

A dataset is read from a database with `table` or `query`, and a transform writes one with `table`. A table name has up to three parts, such as `schema.table`.

The address of a SQLite file is `sqlite:///` and its path. In `connections.yaml`, a relative path starts at the project folder.

The drivers for PostgreSQL and SQLite come with datenstrecke. For another database, add its driver to the [Python environment](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/projects/index.md#the-python-environment>) of the project. If a driver is missing, the error names the package.

## local

A folder that the workers can see.

| Field | Secret | Description |
| --- | --- | --- |
| `root` | No | Required. The folder. |

On the server, the root is relative to the data folder of the project and can't leave it. In `connections.yaml`, the root is relative to the project folder.

## The project connection

Every project has a connection named `project` that needs no setup. On the server, it holds the files that you upload. On a laptop, it's the `data` folder of the project.

## Related pages

- See [Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/connections/index.md>) to add a connection in the Studio.
- See [File formats](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/file-formats/index.md>) for what a file connection reads and writes.
- See the [dataset reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/datasets/index.md#external-datasets>) for how a dataset uses a connection.
