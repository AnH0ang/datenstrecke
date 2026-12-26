from django.urls import path

from datenstrecke.connections import apis

urlpatterns = [
    path("projects/<slug:project>/connections", apis.ConnectionListApi.as_view()),
    path("projects/<slug:project>/connections/<slug:name>", apis.ConnectionSetApi.as_view()),
    path("projects/<slug:project>/connections/<slug:name>/delete", apis.ConnectionDeleteApi.as_view()),
    path("projects/<slug:project>/connections/<slug:name>/test", apis.ConnectionTestApi.as_view()),
    path("projects/<slug:project>/connections/<slug:name>/browse", apis.ConnectionBrowseApi.as_view()),
    path("projects/<slug:project>/channels", apis.ChannelListApi.as_view()),
    path("projects/<slug:project>/channels/<slug:name>", apis.ChannelSetApi.as_view()),
    path("projects/<slug:project>/channels/<slug:name>/delete", apis.ChannelDeleteApi.as_view()),
    path("projects/<slug:project>/channels/<slug:name>/test", apis.ChannelTestApi.as_view()),
]
