import json

import pytest

from datenstrecke.assistant.instructions import instructions_get, schema_parts
from datenstrecke.core.exceptions import ApplicationError


def test_the_parts_come_with_what_they_refer_to():
    assert set(json.loads(schema_parts(["GroupBy"]))) >= {"GroupBy", "Grouping"}
    assert set(json.loads(schema_parts(["NotNull"]))) >= {"NotNull", "Tolerance"}
    # A query refers to every op and a dataset to every check, which would be most of the schema.
    assert "Grouping" not in json.loads(schema_parts(["Query"]))
    dataset = json.loads(schema_parts(["Dataset"]))
    assert "Request" in dataset
    assert "NotNull" not in dataset


def test_unknown_parts_are_named():
    with pytest.raises(ApplicationError, match="No part Nope"):
        schema_parts(["Query", "Nope"])


def test_the_instructions_say_what_is_not_possible():
    assert "only ask" in instructions_get(editing=False, sees_rows=True)
    assert "no rows or values" in instructions_get(editing=True, sees_rows=False)
