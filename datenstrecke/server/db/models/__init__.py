"""Every table. The rest of the server reads them as `m.Run`."""

from datenstrecke.server.db.models.audit_entry import AuditEntry
from datenstrecke.server.db.models.browser_session import BrowserSession
from datenstrecke.server.db.models.check_result import CheckResult
from datenstrecke.server.db.models.connection import Binding, Channel, Connection
from datenstrecke.server.db.models.conversation import Conversation, Message
from datenstrecke.server.db.models.identity import Identity
from datenstrecke.server.db.models.language_model import LanguageModel
from datenstrecke.server.db.models.model_card import ModelCard, ModelNote
from datenstrecke.server.db.models.notebook_session import OPEN, NotebookSession
from datenstrecke.server.db.models.pool import Pool
from datenstrecke.server.db.models.project import MAIN, PROD, MergeRequest, Project, branch_of, environment_of
from datenstrecke.server.db.models.role import Role, RoleBinding
from datenstrecke.server.db.models.run import ACTIVE, IDLE, NodeExecution, Run
from datenstrecke.server.db.models.snapshot import Approval, Pointer, Snapshot, summary_of
from datenstrecke.server.db.models.token import Token
from datenstrecke.server.db.models.trigger_state import TriggerState
from datenstrecke.server.db.models.user import Group, User, membership

__all__ = [
    "ACTIVE",
    "IDLE",
    "MAIN",
    "OPEN",
    "PROD",
    "Approval",
    "AuditEntry",
    "Binding",
    "BrowserSession",
    "Channel",
    "CheckResult",
    "Connection",
    "Conversation",
    "Group",
    "Identity",
    "LanguageModel",
    "MergeRequest",
    "Message",
    "ModelCard",
    "ModelNote",
    "NodeExecution",
    "NotebookSession",
    "Pointer",
    "Pool",
    "Project",
    "Role",
    "RoleBinding",
    "Run",
    "Snapshot",
    "Token",
    "TriggerState",
    "User",
    "branch_of",
    "environment_of",
    "membership",
    "summary_of",
]
