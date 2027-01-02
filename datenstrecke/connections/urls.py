from django.urls import path

from datenstrecke.connections.apis.channels import ChannelDeleteApi, ChannelListApi, ChannelSetApi, ChannelTestApi
from datenstrecke.connections.apis.connections import (
    ConnectionBrowseApi,
    ConnectionDeleteApi,
    ConnectionListApi,
    ConnectionSetApi,
    ConnectionTestApi,
)
from datenstrecke.connections.apis.looks import FileLookApi
from datenstrecke.connections.apis.shared_connections import (
    LentConnectionListApi,
    SharedConnectionDeleteApi,
    SharedConnectionListApi,
    SharedConnectionSetApi,
    SharedConnectionTestApi,
)

urlpatterns = [
    path("projects/<slug:project>/connections", ConnectionListApi.as_view(), name="connection-list"),
    path("projects/<slug:project>/connections/<slug:name>", ConnectionSetApi.as_view(), name="connection-set"),
    path(
        "projects/<slug:project>/connections/<slug:name>/delete",
        ConnectionDeleteApi.as_view(),
        name="connection-delete",
    ),
    path("projects/<slug:project>/connections/<slug:name>/test", ConnectionTestApi.as_view(), name="connection-test"),
    path(
        "projects/<slug:project>/connections/<slug:name>/browse",
        ConnectionBrowseApi.as_view(),
        name="connection-browse",
    ),
    path("projects/<slug:project>/connections/<slug:name>/look", FileLookApi.as_view(), name="file-look"),
    path(
        "projects/<slug:project>/shared-connections",
        LentConnectionListApi.as_view(),
        name="lent-connection-list",
    ),
    path("instance/connections", SharedConnectionListApi.as_view(), name="shared-connection-list"),
    path("instance/connections/<slug:name>", SharedConnectionSetApi.as_view(), name="shared-connection-set"),
    path(
        "instance/connections/<slug:name>/delete",
        SharedConnectionDeleteApi.as_view(),
        name="shared-connection-delete",
    ),
    path(
        "instance/connections/<slug:name>/test",
        SharedConnectionTestApi.as_view(),
        name="shared-connection-test",
    ),
    path("projects/<slug:project>/channels", ChannelListApi.as_view(), name="channel-list"),
    path("projects/<slug:project>/channels/<slug:name>", ChannelSetApi.as_view(), name="channel-set"),
    path("projects/<slug:project>/channels/<slug:name>/delete", ChannelDeleteApi.as_view(), name="channel-delete"),
    path("projects/<slug:project>/channels/<slug:name>/test", ChannelTestApi.as_view(), name="channel-test"),
]
