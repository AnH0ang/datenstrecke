from litestar import Controller, get

from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.schemas import Allowed
from datenstrecke.server.domain.access.scopes import Scope


class GateController(Controller):
    """The proxy asks here before each request to a service that knows no users."""

    path = "/gates"
    tags = ["access"]

    @get("/mlflow", guards=[Requires(Scope.MODEL_READ)])
    async def gate_mlflow(self) -> Allowed:
        """Caddy asks before each request to the MLflow UI, which shows the experiments of every project."""
        return Allowed()

    @get("/temporal", guards=[Requires(Scope.INSTANCE_ADMIN)])
    async def gate_temporal(self) -> Allowed:
        """Caddy asks before each request to the Temporal UI, which shows the workflows of every project."""
        return Allowed()
