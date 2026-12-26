from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.files import FileConnection


class Azure(FileConnection):
    """Azure Blob Storage and Data Lake Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("account_key",)
    type: Literal["azure"] = "azure"
    container: str = Field(description="Container, with an optional prefix")
    account_name: str
    account_key: str = Field(default="", description="Empty uses the credentials of the machine")

    def base(self) -> str:
        return f"az://{self.container}"

    def identity(self) -> str:
        return f"{self.account_name}|{self.base()}"

    def storage(self) -> dict[str, Any]:
        options = {"account_name": self.account_name}
        if self.account_key:
            options["account_key"] = self.account_key
        return {"polars": options, "fsspec": options}
