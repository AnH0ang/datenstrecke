from typing import Literal

from pydantic import BaseModel


class Diagnostic(BaseModel):
    severity: Literal["error", "warning"] = "error"
    message: str
    file: str = ""
    node: str | None = None
    field: str = ""
    line: int = 1
    code: str = "invalid"

    @property
    def located(self) -> str:
        """The message with its place in front."""
        return f"{self.file}:{self.line}: {self.message}"

    def shown(self) -> str:
        at = f"{self.file}:{self.line}" if self.file else "project"
        node = f"{self.node}: " if self.node else ""
        return f"{self.severity:<6} {at}: {node}{self.message}"
