import re

import pytest

from datenstrecke.server.domain.assistant.tools import TOOLS
from datenstrecke.server.settings import ROOT

STUDIO = (ROOT / "frontend/src/widgets/assistant/model/tools.ts").read_text()


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool.label())
def test_the_studio_runs_every_tool_with_its_fields(tool):
    found = re.search(rf"^  {tool.label()}: tool\(\{{\n(.*?)^  \}}\)", STUDIO, re.MULTILINE | re.DOTALL)
    assert found, f"{tool.label()} is missing in tools.ts"
    shape = re.search(r"input: (?:z\.object\(\{(.*?)\}\)|(\w+))", found[1])
    assert shape
    text = shape[1] if shape[2] is None else re.search(rf"const {shape[2]} = z\.object\(\{{(.*?)\}}\)", STUDIO)[1]
    assert set(re.findall(r"(\w+): z\.", text)) == set(tool.model_fields)


def test_a_definition_describes_the_tool():
    definition = TOOLS[0].definition()
    assert definition.name == "flow_get"
    assert definition.description.startswith("All flows")
    assert "description" not in definition.parameters_json_schema
