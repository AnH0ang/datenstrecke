from typing import ClassVar, Literal, override

from pydantic import Field

from datenstrecke.engine.connections.files import BaseFileConnection, given
from datenstrecke.engine.connections.formats import Storage


class Azure(BaseFileConnection):
    """Azure Blob Storage and Data Lake Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("account_key",)
    type: Literal["azure"] = "azure"
    container: str = Field(description="Container, with an optional prefix")
    account_name: str
    account_key: str = Field(default="", description="Empty uses the credentials of the machine")

    def base(self) -> str:
        return f"az://{self.container}"

    @override
    def identity(self) -> str:
        return f"{self.account_name}|{self.base()}"

    @override
    def storage(self) -> Storage:
        options = given(account_name=self.account_name, account_key=self.account_key)
        return Storage(options, options)
