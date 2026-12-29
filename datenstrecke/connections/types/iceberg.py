import re
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, ClassVar, Literal

import polars as pl
import polars.selectors as cs
from pydantic import Field

from datenstrecke.connections.types.base import BaseConnection, Entry
from datenstrecke.connections.types.files import given
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError


@contextmanager
def refusals() -> Generator[None]:
    """What the catalog answers, as an error that the check shows, or as one that is worth another try."""
    try:
        from pyiceberg import exceptions as answer
    except ModuleNotFoundError as error:
        message = "An iceberg connection needs polars[iceberg]. Add it to the dependencies of the project"
        raise DefinitionError(message, field="connection") from error
    try:
        yield
    except (answer.NoSuchNamespaceError, answer.NoSuchTableError) as error:
        raise DefinitionError(f"Not in the catalog: {error}", field="table", code="missing_source") from error
    except (answer.BadRequestError, answer.ForbiddenError, answer.OAuthError, answer.UnauthorizedError) as error:
        raise DefinitionError(f"The catalog refuses this: {error}", field="connection") from error
    except answer.RESTError as error:
        raise ConnectionError(f"The catalog failed: {error}") from error


class Iceberg(BaseConnection):
    """The tables of an Apache Iceberg catalog, such as Polaris, Lakekeeper, Unity Catalog or AWS Glue."""

    secrets: ClassVar[tuple[str, ...]] = ("credential", "token", "secret_access_key")
    tuning: ClassVar[tuple[str, ...]] = ("warehouse", "scope", "access_key_id")
    type: Literal["iceberg"] = "iceberg"
    uri: str = Field(description="Address of the catalog, such as https://catalog.example.com/api/catalog")
    warehouse: str = Field(default="", description="The warehouse in the catalog")
    credential: str = Field(default="", description="Client ID and secret, as ID:SECRET")
    token: str = Field(default="", description="A bearer token, in the place of a credential")
    scope: str = Field(default="", description="What the credential asks for, such as PRINCIPAL_ROLE:ALL for Polaris")
    token_url: str = Field(default="", description="Where the credential gets its token. Empty asks the catalog")
    region: str = Field(default="", description="Only when the catalog gives no access to its bucket, like the rest")
    endpoint_url: str = Field(default="", description="Only for stores other than AWS")
    access_key_id: str = Field(default="", description="Empty uses the credentials of the machine")
    secret_access_key: str = ""

    def identity(self) -> str:
        return f"{self.uri}|{self.warehouse}"

    @refusals()
    def catalog(self) -> Any:
        """REST, Hive or SQL, as the address says. What the catalog hands out for the storage goes first."""
        from pyiceberg.catalog import load_catalog

        settings = {
            "uri": self.uri,
            "warehouse": self.warehouse,
            "credential": self.credential,
            "token": self.token,
            "scope": self.scope,
            "oauth2-server-uri": self.token_url,
            "client.region": self.region,
            "client.access-key-id": self.access_key_id,
            "client.secret-access-key": self.secret_access_key,
            "s3.endpoint": self.endpoint_url,
        }
        return load_catalog("default", **given(**settings), **self.signing())

    def signing(self) -> dict[str, str]:
        """The catalogs of AWS take signed requests. Their address names the service and the region."""
        found = re.match(r"https://(glue|s3tables)\.([a-z0-9-]+)\.amazonaws\.com", self.uri)
        if not found:
            return {}
        return {"rest.sigv4-enabled": "true", "rest.signing-name": found[1], "rest.signing-region": found[2]}

    def name(self, place: Place) -> str:
        if place.table is None or "." not in place.table:
            raise DefinitionError("An iceberg connection takes a table, as namespace.name", field="table")
        return place.table

    @refusals()
    def table(self, place: Place) -> Any:
        name = self.name(place)
        return self.catalog().load_table(name)

    def scan(self, place: Place) -> pl.LazyFrame:
        return pl.scan_iceberg(self.table(place), **place.options)

    @refusals()
    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        catalog, name, rows = self.catalog(), self.name(place), storable(frame)
        if not catalog.table_exists(name):
            created = {"create_if_not_exists": True, "create_namespace_if_not_exists": True}
            rows.sink_iceberg(name, catalog=catalog, mode="append", **created, **place.options)
            return
        table = catalog.load_table(name)
        if place.mode == "merge":
            table.upsert(rows.collect().to_arrow(), join_cols=place.keys)
            return
        if place.mode == "replace":
            columns_replace(table, rows.collect_schema())
        mode = "overwrite" if place.mode == "replace" else "append"
        rows.sink_iceberg(table, mode=mode, schema_mode="merge", **place.options)

    def state(self, place: Place) -> str:
        """A new snapshot of the table, or new columns."""
        table = self.table(place)
        snapshot = table.current_snapshot()
        return f"snapshot {snapshot.snapshot_id if snapshot else None}, schema {table.schema().schema_id}"

    @refusals()
    def browse(self, prefix: str = "") -> list[Entry]:
        catalog = self.catalog()
        tables = [table for namespace in catalog.list_namespaces() for table in catalog.list_tables(namespace)]
        names = sorted(".".join(table) for table in tables)
        return [Entry(name=name, path=name, kind="table") for name in names if name.startswith(prefix)]


def storable(frame: pl.LazyFrame) -> pl.LazyFrame:
    """The types that Iceberg has."""
    return frame.with_columns(
        cs.by_dtype(pl.Int8, pl.Int16, pl.UInt8, pl.UInt16).cast(pl.Int32),
        cs.by_dtype(pl.UInt32).cast(pl.Int64),
        (cs.categorical() | cs.enum()).cast(pl.String),
        cs.datetime(time_zone=None).dt.cast_time_unit("us"),
        cs.datetime(time_zone="*").dt.convert_time_zone("UTC").dt.cast_time_unit("us"),
    )


def columns_replace(table: Any, schema: pl.Schema) -> None:
    """In one step. Polars takes all columns away first, and a REST catalog refuses that the second time."""
    with table.update_schema(allow_incompatible_changes=True) as update:
        update.union_by_name(schema.to_arrow())
        for field in table.schema().fields:
            if field.name not in schema:
                update.delete_column(field.name)
