from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.merging import STAGE
from datenstrecke.engine.connections.rows import BATCH, BaseRowsConnection
from datenstrecke.engine.errors import DefinitionError


class SqlServer(BaseRowsConnection):
    """Microsoft SQL Server, or Azure SQL."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
    dialect: ClassVar[str] = "mssql"
    module: ClassVar[str] = "pymssql"
    package: ClassVar[str] = "pymssql"
    listing: ClassVar[str] = "SELECT table_schema + '.' + table_name AS name FROM information_schema.tables"
    stage: ClassVar[str] = f"#{STAGE}"
    stage_prefixes: ClassVar[list[str]] = []
    type: Literal["sqlserver"] = "sqlserver"
    host: str = Field(description="Such as server.database.windows.net")
    port: int = 1433
    database: str
    user: str
    password: str = ""
    encryption: Literal["preferred", "required"] = "preferred"

    def identity(self) -> str:
        return f"sqlserver://{self.host}:{self.port}/{self.database}"

    def connect(self) -> Any:
        return self.driver().connect(
            server=self.host,
            port=str(self.port),
            database=self.database,
            user=self.user,
            password=self.password,
            login_timeout=10,
            **({"encryption": "require"} if self.encryption == "required" else {}),
        )

    def insert(self, connection: Any, target: Any, frame: pl.DataFrame) -> None:
        """Bulk copy, because the driver sends a round trip for each row otherwise. It counts columns by position."""
        name = connection.dialect.identifier_preparer.format_table(target)
        found = [
            column[0].lower() for column in connection.exec_driver_sql(f"SELECT TOP 0 * FROM {name}").cursor.description
        ]
        if missing := [column for column in frame.columns if column.lower() not in found]:
            raise DefinitionError(f"The table has no column {', '.join(missing)}", field="table")
        places = [found.index(column.lower()) + 1 for column in frame.columns]
        driver = connection.connection.driver_connection
        driver.bulk_copy(name, frame.iter_rows(), column_ids=places, batch_size=BATCH, tablock=True)
