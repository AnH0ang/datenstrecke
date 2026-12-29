from typing import Any, ClassVar, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.connections.types.merging import merge_statement
from datenstrecke.connections.types.rows import BaseRowsConnection
from datenstrecke.connections.types.tunneled import BaseTunneledConnection


class Oracle(BaseRowsConnection):
    """Oracle Database, without the client of Oracle."""

    secrets: ClassVar[tuple[str, ...]] = ("password", *BaseTunneledConnection.ssh_secrets)
    tuning: ClassVar[tuple[str, ...]] = ("ssh_user", "service_name", "user")
    dialect: ClassVar[str] = "oracle"
    module: ClassVar[str] = "oracledb"
    package: ClassVar[str] = "oracledb"
    listing: ClassVar[str] = (
        "SELECT owner || '.' || table_name AS name FROM all_tab_comments WHERE table_name NOT LIKE 'BIN$%' "
        "AND owner NOT IN (SELECT username FROM all_users WHERE oracle_maintained = 'Y')"
    )
    stage_prefixes: ClassVar[list[str]] = ["GLOBAL TEMPORARY"]
    type: Literal["oracle"] = "oracle"
    host: str = Field(description="Such as db.example.com")
    port: int = 1521
    service_name: str = Field(description="The service of the database, such as FREEPDB1")
    user: str
    password: str = ""
    encryption: Literal["none", "verified"] = Field(
        default="none", description="verified uses TLS and checks the certificate of the server"
    )

    @model_validator(mode="after")
    def certificate_checkable(self) -> Self:
        if self.ssh_host and self.encryption == "verified":
            raise ValueError(
                "The driver cannot check a certificate through an SSH server, which encrypts the way to it"
            )
        return self

    def identity(self) -> str:
        return self.behind(f"oracle://{self.host}:{self.port}/{self.service_name}")

    def connect(self) -> Any:
        host, port = self.way(self.host, self.port)
        connection = self.driver().connect(
            host=host,
            port=port,
            service_name=self.service_name,
            user=self.user,
            password=self.password,
            protocol="tcps" if self.encryption == "verified" else "tcp",
            tcp_connect_timeout=10,
        )
        # The driver drops the time zone of a value, which then counts as one of the session.
        connection.cursor().execute("ALTER SESSION SET TIME_ZONE = 'UTC'")
        return connection

    def merging(self, connection: Any, target: Any, stage: Any, keys: list[str]) -> list[Any]:
        """Most versions cannot update one table from another, except with this statement."""
        from sqlalchemy import text

        names = connection.dialect.identifier_preparer
        columns = [column.name for column in stage.c]
        merge = merge_statement(names.format_table(target), names.format_table(stage), columns, keys, names.quote)
        # A colon in the name of a column would count as a parameter.
        return [text(merge.replace(":", r"\:"))]
