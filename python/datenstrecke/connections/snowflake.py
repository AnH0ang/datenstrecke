import re
from typing import Any, ClassVar, Literal

import polars as pl

from datenstrecke.connections.base import given
from datenstrecke.connections.drivers import BaseDriverConnection


class Snowflake(BaseDriverConnection):
    """Snowflake."""

    dialect: ClassVar[str] = "snowflake"
    module: ClassVar[str] = "adbc_driver_snowflake.dbapi"
    package: ClassVar[str] = "adbc-driver-snowflake"
    listing: ClassVar[str] = (
        "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
        "WHERE table_schema <> 'INFORMATION_SCHEMA'"
    )
    type: Literal["snowflake"] = "snowflake"
    account: str
    database: str
    warehouse: str = ""
    role: str = ""
    user: str
    password: str = ""
    private_key: str = ""
    private_key_passphrase: str = ""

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
        plain = [name for name in frame.columns if re.fullmatch(r"[a-z_][a-z0-9_$]*", name)]
        with self.connect() as connection:
            frame.rename({name: name.upper() for name in plain}).write_database(
                table.upper(), connection, if_table_exists=mode, engine="adbc"
            )
