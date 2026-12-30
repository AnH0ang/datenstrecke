import re
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.connections.types.drivers import BaseDriverConnection
from datenstrecke.connections.types.fields import Multiline
from datenstrecke.connections.types.files import given
from datenstrecke.connections.types.merging import STAGE, merge_statement
from datenstrecke.core.expressions import quoted


class Snowflake(BaseDriverConnection):
    """Snowflake."""

    secrets: ClassVar[tuple[str, ...]] = ("password", "private_key", "private_key_passphrase")
    tuning: ClassVar[tuple[str, ...]] = ("database", "warehouse", "role", "user")
    dialect: ClassVar[str] = "snowflake"
    module: ClassVar[str] = "adbc_driver_snowflake.dbapi"
    package: ClassVar[str] = "adbc-driver-snowflake"
    listing: ClassVar[str] = (
        "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
        "WHERE table_schema <> 'INFORMATION_SCHEMA'"
    )
    type: Literal["snowflake"] = "snowflake"
    account: str = Field(description="Such as myorg-account123")
    database: str
    warehouse: str = Field(default="", description="Empty uses the default of the user")
    role: str = Field(default="", description="Empty uses the default of the user")
    user: str
    password: str = Field(default="", description="A password, or a programmatic access token")
    private_key: Multiline = Field(default="", description="In the place of a password: a key in PEM format")
    private_key_passphrase: str = Field(default="", description="Only for a private key that is encrypted")

    def identity(self) -> str:
        return f"snowflake://{self.account}/{self.database}"

    def connect(self) -> Any:
        option = "adbc.snowflake.sql"
        settings = {
            "username": self.user,
            "password": self.password,
            f"{option}.account": self.account,
            f"{option}.db": self.database,
            f"{option}.warehouse": self.warehouse,
            f"{option}.role": self.role,
            f"{option}.auth_type": "auth_jwt" if self.private_key else "",
            f"{option}.client_option.jwt_private_key_pkcs8_value": self.private_key,
            f"{option}.client_option.jwt_private_key_pkcs8_password": self.private_key_passphrase,
            # The driver tries for five minutes otherwise.
            f"{option}.client_option.login_timeout": "20s",
        }
        return self.driver().connect(db_kwargs=given(**settings))

    def write(self, frame: pl.DataFrame, table: str, mode: Any) -> None:
        """The driver takes names as they are. In upper case they can be used in SQL without quotes."""
        with self.connect() as connection:
            frame.rename(plain_upper).write_database(table.upper(), connection, if_table_exists=mode, engine="adbc")

    def merge(self, frame: pl.DataFrame, table: str, keys: list[str]) -> None:
        """Through a temporary table, with one statement that changes the table all at once."""
        rows, target, stage = frame.rename(plain_upper), table.upper(), STAGE.upper()
        self.write(frame.clear(), table, "append")
        with self.connect() as connection, connection.cursor() as cursor:
            columns = ", ".join(map(quoted, rows.columns))
            cursor.execute(f"CREATE TEMPORARY TABLE {stage} AS SELECT {columns} FROM {target} LIMIT 0")
            rows.write_database(stage, connection, if_table_exists="append", engine="adbc")
            cursor.execute(merge_statement(target, stage, rows.columns, [plain_upper(key) for key in keys], quoted))
            connection.commit()


def plain_upper(name: str) -> str:
    """The name of a column in upper case, unless it needs quotes anyway."""
    return name.upper() if re.fullmatch(r"[a-z_][a-z0-9_$]*", name) else name
