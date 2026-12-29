from io import BytesIO
from typing import Any, ClassVar, Literal
from uuid import uuid4

import polars as pl

from datenstrecke.connections.drivers import BaseDriverConnection
from datenstrecke.errors import DefinitionError


class Databricks(BaseDriverConnection):
    """The tables of Unity Catalog, through a SQL warehouse of Databricks."""

    dialect: ClassVar[str] = "databricks"
    module: ClassVar[str] = "databricks.sql"
    package: ClassVar[str] = "databricks-sql-connector[pyarrow]"
    listing: ClassVar[str] = (
        "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
        "WHERE table_schema <> 'information_schema'"
    )
    type: Literal["databricks"] = "databricks"
    host: str
    http_path: str
    catalog: str
    token: str = ""
    volume: str = ""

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
