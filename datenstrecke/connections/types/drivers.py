"""The databases that need a driver of their own."""

from abc import abstractmethod
from importlib import import_module
from typing import Any, ClassVar

from datenstrecke.connections.types.databases import BaseDatabaseConnection
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError


class BaseDriverConnection(BaseDatabaseConnection):
    dialect: ClassVar[str]
    """Its SQL, by the name that Polars and SQLAlchemy have for it."""
    module: ClassVar[str]
    """The driver. It is imported late, because only a project that uses it has it."""
    package: ClassVar[str]
    """What to install for the driver."""
    listing: ClassVar[str]
    """The query for the names of all tables."""

    @abstractmethod
    def connect(self) -> Any:
        """Open a connection. The credentials are arguments of the driver, so no address holds them."""

    def driver(self) -> Any:
        try:
            return import_module(self.module)
        except ModuleNotFoundError as error:
            message = f"A {self.type} connection needs {self.package}. Add it to the dependencies of the project"
            raise DefinitionError(message, field="connection") from error

    def source(self) -> dict[str, Any]:
        self.driver()
        return {"connection": self.connect, "dialect": self.dialect}

    def tables(self) -> list[str]:
        return self.scan(Place(query=self.listing)).collect().to_series().to_list()
