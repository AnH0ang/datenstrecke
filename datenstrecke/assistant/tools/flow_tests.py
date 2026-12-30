from typing import Any, ClassVar

from pydantic import BaseModel, Field

from datenstrecke.assistant.tools.base import BaseTool

type Rows = dict[str, list[dict[str, Any]]]


class FlowTestsGet(BaseTool):
    """What a flow test of a transform needs: its definition, the columns of its ports, and the tests that it has.

    A flow test gives a transform a few made-up rows and compares what comes out with the rows that should.
    """

    transform: str


class FlowTestDraft(BaseModel):
    name: str = Field(description="What has to be true, such as refunds_are_left_out")
    protects: str = Field(min_length=1, description="What would go wrong unnoticed without it, in one short sentence")
    inputs: Rows = Field(description="Every input port with its rows. A row is column to value")
    expect: Rows = Field(description="Output port with the rows that it should give, with all of its columns")


class FlowTestsPropose(BaseTool):
    """Propose flow tests for a transform. All go into one call, at most five.

    Make the rows up: few of them, with the cases that go wrong, such as a null, a tie or an empty group. Never take
    rows of the data. Work out the expected rows from what the transform is for, not from its code. The Studio runs
    each test and shows the person whether it passes. One that fails can be right, because the transform can be wrong:
    never change an expected row only to make it pass. What the person takes is saved on their branch.
    """

    changes: ClassVar[bool] = True

    transform: str
    tests: list[FlowTestDraft] = Field(min_length=1, max_length=5)
