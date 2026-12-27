import ssl
from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.rows import BaseRowsConnection


class MySql(BaseRowsConnection):
    """MySQL, MariaDB, or a service that speaks their protocol."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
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
        return f"mysql://{self.host}:{self.port}/{self.database}"

    def connect(self) -> Any:
        return self.driver().connect(
            host=self.host,
            port=self.port,
            database=self.database,
            user=self.user,
            password=self.password,
            ssl=self.encrypted(),
        )

    def encrypted(self) -> ssl.SSLContext | None:
        """With a context the driver insists on encryption. Without one it encrypts when the server can."""
        if self.encryption == "preferred":
            return None
        context = ssl.create_default_context()
        if self.encryption == "required":
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        return context
