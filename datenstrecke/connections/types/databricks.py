from io import BytesIO
from typing import Any, ClassVar, Literal
from uuid import uuid4

import polars as pl
from pydantic import Field

from datenstrecke.connections.types.drivers import BaseDriverConnection
from datenstrecke.core.exceptions import DefinitionError


class Databricks(BaseDriverConnection):
    """The tables of Unity Catalog, through a SQL warehouse of Databricks."""

    secrets: ClassVar[tuple[str, ...]] = ("token",)
    tuning: ClassVar[tuple[str, ...]] = ("catalog", "volume")
    dialect: ClassVar[str] = "databricks"
    module: ClassVar[str] = "databricks.sql"
    package: ClassVar[str] = "databricks-sql-connector[pyarrow]"
    listing: ClassVar[str] = (
        "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
        "WHERE table_schema <> 'information_schema'"
    )
    type: Literal["databricks"] = "databricks"
    host: str = Field(description="Such as dbc-a1b2345c-d6e7.cloud.databricks.com")
    http_path: str = Field(description="Of the SQL warehouse, such as /sql/1.0/warehouses/a1b234c567d8e9fa")
    catalog: str = Field(description="The catalog of the tables that name no other one, such as main")
    token: str = Field(default="", description="An access token of a user or a service principal")
    volume: str = Field(
        default="",
        pattern=r"^(\w+\.\w+\.\w+)?$",
        description="Only to write: a volume for uploads, such as main.default.staging",
    )

    def identity(self) -> str:
        return f"databricks://{self.host}/{self.catalog}"

    def connect(self) -> Any:
        return self.driver().connect(
            server_hostname=self.host, http_path=self.http_path, access_token=self.token, catalog=self.catalog
        )

    def write(self, frame: pl.DataFrame, table: str, mode: str) -> None:
        """Through a file in a volume, because an INSERT takes only a few values at a time."""
        if not self.volume:
            raise DefinitionError(
                "Name a volume in the connection. Databricks takes the rows from there", field="connection"
            )
        path = f"/Volumes/{self.volume.replace('.', '/')}/datenstrecke-{uuid4().hex}.parquet"
        columns = ", ".join(f"`{name.replace('`', '``')}`" for name in frame.columns)
        rows = f"SELECT {columns} FROM read_files('{path}', format => 'parquet')"
        file = BytesIO()
        frame.write_parquet(file)
        file.seek(0)
        with self.connect() as connection, connection.cursor() as cursor:
            cursor.execute(f"PUT '__input_stream__' INTO '{path}' OVERWRITE", input_stream=file)
            try:
                if mode == "replace":
                    cursor.execute(f"CREATE OR REPLACE TABLE {table} AS {rows}")
                else:
                    cursor.execute(f"CREATE TABLE IF NOT EXISTS {table} AS {rows} LIMIT 0")
                    cursor.execute(f"INSERT INTO {table} BY NAME {rows}")
            finally:
                cursor.execute(f"REMOVE '{path}'")
