from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.connections.types.file_format import Storage
from datenstrecke.connections.types.files import BaseFileConnection, given


class Azure(BaseFileConnection):
    """Azure Blob Storage and Data Lake Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("account_key",)
    tuning: ClassVar[tuple[str, ...]] = ("container",)
    type: Literal["azure"] = "azure"
    container: str = Field(description="Container, with an optional prefix")
    account_name: str
    account_key: str = Field(default="", description="Empty uses the credentials of the machine")

    def base(self) -> str:
        return f"az://{self.container}"

    def identity(self) -> str:
        return f"{self.account_name}|{self.base()}"

    def storage(self) -> Storage:
        options = given(account_name=self.account_name, account_key=self.account_key)
        return Storage(options, options)
