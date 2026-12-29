from django.urls import path

from datenstrecke.connections import apis

urlpatterns = [
    path("projects/<slug:project>/connections", apis.ConnectionListApi.as_view(), name="connection-list"),
    path("projects/<slug:project>/connections/<slug:name>", apis.ConnectionSetApi.as_view(), name="connection-set"),
    path(
        "projects/<slug:project>/connections/<slug:name>/delete",
        apis.ConnectionDeleteApi.as_view(),
        name="connection-delete",
    ),
    path(
        "projects/<slug:project>/connections/<slug:name>/test", apis.ConnectionTestApi.as_view(), name="connection-test"
    ),
    path(
        "projects/<slug:project>/connections/<slug:name>/browse",
        apis.ConnectionBrowseApi.as_view(),
        name="connection-browse",
    ),
    path(
        "projects/<slug:project>/shared-connections",
        apis.LentConnectionListApi.as_view(),
        name="lent-connection-list",
    ),
    path("instance/connections", apis.SharedConnectionListApi.as_view(), name="shared-connection-list"),
    path("instance/connections/<slug:name>", apis.SharedConnectionSetApi.as_view(), name="shared-connection-set"),
    path(
        "instance/connections/<slug:name>/delete",
        apis.SharedConnectionDeleteApi.as_view(),
        name="shared-connection-delete",
    ),
    path(
        "instance/connections/<slug:name>/test",
        apis.SharedConnectionTestApi.as_view(),
        name="shared-connection-test",
    ),
    path("projects/<slug:project>/channels", apis.ChannelListApi.as_view(), name="channel-list"),
    path("projects/<slug:project>/channels/<slug:name>", apis.ChannelSetApi.as_view(), name="channel-set"),
    path("projects/<slug:project>/channels/<slug:name>/delete", apis.ChannelDeleteApi.as_view(), name="channel-delete"),
    path("projects/<slug:project>/channels/<slug:name>/test", apis.ChannelTestApi.as_view(), name="channel-test"),
]
