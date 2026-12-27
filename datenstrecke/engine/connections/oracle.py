from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.rows import BaseRowsConnection


class Oracle(BaseRowsConnection):
    """Oracle Database, without the client of Oracle."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
    dialect: ClassVar[str] = "oracle"
    module: ClassVar[str] = "oracledb"
    package: ClassVar[str] = "oracledb"
    listing: ClassVar[str] = (
        "SELECT owner || '.' || table_name AS name FROM all_tab_comments WHERE table_name NOT LIKE 'BIN$%' "
        "AND owner NOT IN (SELECT username FROM all_users WHERE oracle_maintained = 'Y')"
    )
    type: Literal["oracle"] = "oracle"
    host: str = Field(description="Such as db.example.com")
    port: int = 1521
    service_name: str = Field(description="The service of the database, such as FREEPDB1")
    user: str
    password: str = ""
    encryption: Literal["none", "verified"] = Field(
        default="none", description="verified uses TLS and checks the certificate of the server"
    )

    def identity(self) -> str:
        return f"oracle://{self.host}:{self.port}/{self.service_name}"

    def connect(self) -> Any:
        connection = self.driver().connect(
            host=self.host,
            port=self.port,
            service_name=self.service_name,
            user=self.user,
            password=self.password,
            protocol="tcps" if self.encryption == "verified" else "tcp",
            tcp_connect_timeout=10,
        )
        # The driver drops the time zone of a value, which then counts as one of the session.
        connection.cursor().execute("ALTER SESSION SET TIME_ZONE = 'UTC'")
        return connection
