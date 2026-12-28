"""What a process has one of."""

from datenstrecke.server.db.config import config_make
from datenstrecke.server.settings import settings_get

alchemy = config_make(settings_get().database)
