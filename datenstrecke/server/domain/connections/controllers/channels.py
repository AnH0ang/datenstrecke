from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.connections import schemas as s
from datenstrecke.server.domain.connections.services.channels import ChannelService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class ChannelController(Controller):
    path = "/projects/{project:str}/channels"
    tags = ["connections"]
    dependencies = {"channels": Provide(ChannelService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.CONNECTION_READ)])
    async def channel_list(self, current_project: m.Project, channels: ChannelService) -> s.ChannelList:
        """Where the notifications of a project can go, and how the last message to each channel ended."""
        return s.ChannelList([s.Channel.of(channel) for channel in await channels.of_project(current_project)])

    @post("/{name:str}", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def channel_set(
        self,
        name: str,
        data: s.ChannelInput,
        current_project: m.Project,
        channels: ChannelService,
        db_session: Session,
    ) -> s.Channel:
        """Create or change a channel for notifications. The address of a webhook stays as it is when it is left out."""
        channel = await channels.define(current_project, name, data)
        await db_session.commit()
        return s.Channel.of(channel)

    @post("/{name:str}/delete", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def channel_delete(
        self, name: str, current_project: m.Project, channels: ChannelService, db_session: Session
    ) -> Deleted:
        """Delete a channel. A manifest that still names it is no error, and the notifications to it end."""
        await channels.remove(await channels.get_one(project_id=current_project.id, name=name))
        await db_session.commit()
        return Deleted()

    @post("/{name:str}/test", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def channel_test(
        self,
        name: str,
        current_project: m.Project,
        channels: ChannelService,
        principal: Principal,
        db_session: Session,
    ) -> s.Channel:
        """Send a test message to a channel. When that fails, `send_error` in the answer says why."""
        channel = await channels.get_one(project_id=current_project.id, name=name)
        text = f"{principal.user.label} sent a test message from datenstrecke"
        title = f"{current_project.slug}: test message"
        await channels.send(channel, title=title, text=text, event={"event": "test"})
        await db_session.commit()
        return s.Channel.of(channel)
