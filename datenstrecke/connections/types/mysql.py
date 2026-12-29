import socket
import ssl
from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.connections.types.rows import BaseRowsConnection
from datenstrecke.connections.types.tunneled import BaseTunneledConnection


class MySql(BaseRowsConnection):
    """MySQL, MariaDB, or a service that speaks their protocol."""

    secrets: ClassVar[tuple[str, ...]] = ("password", *BaseTunneledConnection.ssh_secrets)
    tuning: ClassVar[tuple[str, ...]] = ("ssh_user", "database", "user")
    dialect: ClassVar[str] = "mysql"
    module: ClassVar[str] = "pymysql"
    package: ClassVar[str] = "pymysql[rsa]"
    listing: ClassVar[str] = "SELECT table_name AS name FROM information_schema.tables WHERE table_schema = DATABASE()"
    type: Literal["mysql"] = "mysql"
    host: str = Field(description="Such as db.example.com")
    port: int = 3306
    database: str
    user: str
    password: str = ""
    encryption: Literal["preferred", "required", "verified"] = Field(
        default="preferred", description="verified also checks the certificate of the server"
    )

    def identity(self) -> str:
        return self.behind(f"mysql://{self.host}:{self.port}/{self.database}")

    def connect(self) -> Any:
        connection = self.driver().connect(
            host=self.host,
            port=self.port,
            database=self.database,
            user=self.user,
            password=self.password,
            ssl=self.encrypted(),
            defer_connect=True,
        )
        # The certificate has to belong to the database, also when the way there begins on this machine.
        connection.connect(socket.create_connection(self.way(self.host, self.port), 10) if self.ssh_host else None)
        return connection

    def encrypted(self) -> ssl.SSLContext | None:
        """With a context the driver insists on encryption. Without one it encrypts when the server can."""
        if self.encryption == "preferred":
            return None
        context = ssl.create_default_context()
        if self.encryption == "required":
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        return context
