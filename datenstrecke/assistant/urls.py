from django.urls import path

from datenstrecke.assistant.apis import conversations, language_models

urlpatterns = [
    path(
        "projects/<slug:project>/language-models",
        language_models.LanguageModelListApi.as_view(),
        name="language-model-list",
    ),
    path(
        "projects/<slug:project>/language-models/<slug:name>",
        language_models.LanguageModelSetApi.as_view(),
        name="language-model-set",
    ),
    path(
        "projects/<slug:project>/language-models/<slug:name>/delete",
        language_models.LanguageModelDeleteApi.as_view(),
        name="language-model-delete",
    ),
    path(
        "projects/<slug:project>/language-models/<slug:name>/test",
        language_models.LanguageModelTestApi.as_view(),
        name="language-model-test",
    ),
    path(
        "projects/<slug:project>/conversations",
        conversations.ConversationListApi.as_view(),
        name="conversation-list",
    ),
    path(
        "projects/<slug:project>/conversations/latest",
        conversations.ConversationLatestApi.as_view(),
        name="conversation-latest",
    ),
    path(
        "projects/<slug:project>/conversations/<uuid:conversation>",
        conversations.ConversationGetApi.as_view(),
        name="conversation-get",
    ),
    path(
        "projects/<slug:project>/conversations/<uuid:conversation>/update",
        conversations.ConversationUpdateApi.as_view(),
        name="conversation-update",
    ),
    path(
        "projects/<slug:project>/conversations/<uuid:conversation>/delete",
        conversations.ConversationDeleteApi.as_view(),
        name="conversation-delete",
    ),
    path(
        "projects/<slug:project>/conversations/<uuid:conversation>/answers",
        conversations.AnswerCreateApi.as_view(),
        name="answer-create",
    ),
]
