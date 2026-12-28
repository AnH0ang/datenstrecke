"""Every operation of the API."""

from datenstrecke.server.domain.access.controllers.audit import AuditController
from datenstrecke.server.domain.access.controllers.gates import GateController
from datenstrecke.server.domain.access.controllers.members import InstanceMemberController, MemberController
from datenstrecke.server.domain.access.controllers.roles import RoleController
from datenstrecke.server.domain.accounts.controllers.service_accounts import ServiceAccountController
from datenstrecke.server.domain.accounts.controllers.session import SessionController
from datenstrecke.server.domain.accounts.controllers.tokens import TokenController
from datenstrecke.server.domain.assistant.controllers.conversations import ConversationController
from datenstrecke.server.domain.assistant.controllers.language_models import LanguageModelController
from datenstrecke.server.domain.connections.controllers.channels import ChannelController
from datenstrecke.server.domain.connections.controllers.connections import ConnectionController
from datenstrecke.server.domain.explorations.controllers import ExplorationController
from datenstrecke.server.domain.flows.controllers.graphs import GraphController
from datenstrecke.server.domain.flows.controllers.schemas import SchemaController
from datenstrecke.server.domain.flows.controllers.tasks import TaskController
from datenstrecke.server.domain.notebooks.controllers import NotebookController, NotebookGateController
from datenstrecke.server.domain.projects.controllers.branches import BranchController
from datenstrecke.server.domain.projects.controllers.changes import ChangeController
from datenstrecke.server.domain.projects.controllers.commits import CommitController
from datenstrecke.server.domain.projects.controllers.files import FileController
from datenstrecke.server.domain.projects.controllers.projects import ProjectController
from datenstrecke.server.domain.projects.controllers.uploads import UploadController
from datenstrecke.server.domain.registry.controllers.evaluations import EvaluationController
from datenstrecke.server.domain.registry.controllers.models import ModelController
from datenstrecke.server.domain.registry.controllers.versions import VersionController
from datenstrecke.server.domain.runs.controllers.instance import InstanceController
from datenstrecke.server.domain.runs.controllers.nodes import NodeController
from datenstrecke.server.domain.runs.controllers.runs import RunController
from datenstrecke.server.domain.runs.controllers.triggers import TriggerController

CONTROLLERS = [
    AuditController,
    BranchController,
    ChangeController,
    ChannelController,
    CommitController,
    ConnectionController,
    ConversationController,
    EvaluationController,
    ExplorationController,
    FileController,
    GateController,
    GraphController,
    InstanceController,
    InstanceMemberController,
    LanguageModelController,
    MemberController,
    ModelController,
    NodeController,
    NotebookController,
    NotebookGateController,
    ProjectController,
    RoleController,
    RunController,
    SchemaController,
    ServiceAccountController,
    SessionController,
    TaskController,
    TokenController,
    TriggerController,
    UploadController,
    VersionController,
]
