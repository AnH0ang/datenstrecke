import uuid

import pytest
from django.urls import reverse

from datenstrecke.assistant.models import Conversation, Message
from datenstrecke.users.tests.factories import UserFactory

ID = str(uuid.uuid4())
QUESTION = {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "Add a filter"}]}


def answered(output: object, call: str = "c1") -> dict:
    """The answer of the assistant, after the Studio has run its tool."""
    tool = {"type": "tool-flow_get", "toolCallId": call, "state": "output-available", "input": {}, "output": output}
    return {"id": "m2", "role": "assistant", "parts": [tool]}


async def reader(messages, info):
    """Reads the flow first, and then says what it found."""
    from pydantic_ai.messages import ToolReturnPart
    from pydantic_ai.models.function import DeltaToolCall

    found = [part.content for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
    if found:
        yield f"I see {found[0]}"
    else:
        yield {0: DeltaToolCall(name="flow_get", json_args="{}", tool_call_id="c1")}


def text_of(chunks: list[dict]) -> str:
    return "".join(chunk["delta"] for chunk in chunks if chunk["type"] == "text-delta")


def test_the_studio_runs_the_tools_of_an_answer(gpt, owner, speaks, ask, client_of):
    speaks(reader)
    first = ask(owner, ID, QUESTION)
    assert [chunk["toolName"] for chunk in first if chunk["type"] == "tool-input-available"] == ["flow_get"]
    assert text_of(ask(owner, ID, QUESTION, answered("two nodes"))) == "I see two nodes"

    latest = client_of(owner).get(reverse("api:assistant:conversation-latest", args=["shop"])).json()
    assert latest["id"] == ID
    assert [message["role"] for message in latest["messages"]] == ["user", "assistant", "assistant"]
    assert latest["messages"][1]["parts"][0]["output"] == "two nodes"
    assert latest["messages"][-1]["parts"][-1]["text"] == "I see two nodes"


def test_a_conversation_belongs_to_one_person(gpt, owner, speaks, ask, client_of):
    from datenstrecke.access.tests.factories import BindingFactory

    speaks(reader)
    ask(owner, ID, QUESTION)
    other = UserFactory()
    BindingFactory(user=other, role_name="analyst", project=gpt.project)
    latest = client_of(other).get(reverse("api:assistant:conversation-latest", args=["shop"])).json()
    assert latest == {"id": None, "messages": []}
    delete = reverse("api:assistant:conversation-delete", args=["shop", ID])
    assert client_of(other).post(delete).status_code == 404
    # Nor can anybody write into it by its ID.
    assert [chunk["type"] for chunk in ask(other, ID, QUESTION)][-1] in ("error", "finish")
    assert Conversation.objects.get().user == owner

    assert client_of(owner).post(delete).json() == {"deleted": True}
    assert not Message.objects.exists()


@pytest.mark.parametrize(
    ("editing", "sees_rows", "missing"),
    [
        (True, True, set()),
        (True, False, {"preview_create"}),
        (False, True, {"nodes_set", "nodes_delete", "node_rename"}),
    ],
)
def test_the_tools_depend_on_the_mode_and_on_the_model(gpt, owner, speaks, ask, editing, sees_rows, missing):
    from datenstrecke.assistant.tools import TOOLS

    offered = set()

    async def look(messages, info):
        offered.update(tool.name for tool in info.function_tools)
        yield "Hello"

    speaks(look)
    gpt.sees_rows = sees_rows
    gpt.save()
    ask(owner, ID, QUESTION, editing=editing)
    assert {"schema_get", *(tool.label() for tool in TOOLS)} - offered == missing


def test_the_server_answers_what_the_schema_says(gpt, owner, speaks, ask):
    from pydantic_ai.messages import ToolReturnPart
    from pydantic_ai.models.function import DeltaToolCall

    async def look(messages, info):
        found = [part.content for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if found:
            yield f"{'group_by' in found[0]} {'Grouping' in found[0]}"
        else:
            yield {0: DeltaToolCall(name="schema_get", json_args='{"parts": ["GroupBy"]}', tool_call_id="c1")}

    speaks(look)
    assert text_of(ask(owner, ID, QUESTION)) == "True True"


def test_a_new_question_goes_on_where_the_last_one_ended(gpt, owner, speaks, ask):
    async def count(messages, info):
        yield f"{len(messages)} messages"

    speaks(count)
    ask(owner, ID, QUESTION)
    # The Studio sends only what is new. The rest is on the server.
    assert text_of(ask(owner, ID, {**QUESTION, "id": "m3"})) == "3 messages"


def test_a_tool_that_was_stopped_does_not_block_the_next_question(gpt, owner, speaks, ask):
    speaks(reader)
    ask(owner, ID, QUESTION)
    tool = {"type": "tool-flow_get", "toolCallId": "c1", "state": "output-error", "input": {}, "errorText": "Stopped"}
    stopped = {"id": "m2", "role": "assistant", "parts": [tool]}
    chunks = ask(owner, ID, stopped, {**QUESTION, "id": "m3"})
    assert "error" not in {chunk["type"] for chunk in chunks}


def test_an_error_of_the_model_says_what_is_wrong(gpt, owner, speaks, ask):
    async def refuse(messages, info):
        from pydantic_ai.exceptions import ModelHTTPError

        raise ModelHTTPError(401, "gpt", {"error": {"message": "Incorrect key"}})
        yield ""

    speaks(refuse)
    errors = [chunk["errorText"] for chunk in ask(owner, ID, QUESTION) if chunk["type"] == "error"]
    assert errors == ["The language model answered 401. The key is wrong. Incorrect key"]


def test_too_many_answers_at_once_are_refused(gpt, owner, speaks, ask, monkeypatch):
    from threading import BoundedSemaphore

    from datenstrecke.assistant.services import answers

    seats = BoundedSemaphore(1)
    monkeypatch.setattr(answers, "SEATS", seats)
    speaks(reader)
    with seats:
        assert "busy" in ask(owner, ID, QUESTION)[0]["errorText"]
    assert "error" not in {chunk["type"] for chunk in ask(owner, ID, QUESTION)}
    # The seat is free again.
    assert seats.acquire(blocking=False)


def test_messages_that_make_no_sense_are_refused(gpt, owner, client_of):
    body = {"language_model": "gpt", "editing": True, "messages": [{"id": "m1", "role": "nobody"}]}
    address = reverse("api:assistant:answer-create", args=["shop", ID])
    answer = client_of(owner).post(address, body, format="json")
    assert (answer.status_code, answer.json()["errors"][0]["code"]) == (400, "invalid_messages")


def test_a_viewer_has_no_assistant(gpt, client_of):
    from datenstrecke.access.tests.factories import BindingFactory

    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=gpt.project)
    answer = client_of(viewer).get(reverse("api:assistant:conversation-latest", args=["shop"]))
    assert answer.status_code == 403
