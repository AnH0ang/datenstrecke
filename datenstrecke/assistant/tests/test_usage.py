from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolReturnPart, UserPromptPart
from pydantic_ai.usage import RequestUsage

from datenstrecke.assistant.usage import Usage, usages_read

QUESTION = ModelRequest(parts=[UserPromptPart("Add a filter")])
RESULT = ModelRequest(parts=[ToolReturnPart("flow_get", "two nodes", "c1")])


def answer(**usage):
    return ModelResponse(parts=[TextPart("Done")], usage=RequestUsage(**usage))


def test_all_steps_of_an_answer_count_and_a_new_question_starts_again():
    first = answer(input_tokens=1000, output_tokens=20)
    second = answer(input_tokens=1100, output_tokens=30, cache_read_tokens=900)
    third = answer(input_tokens=1200, output_tokens=5)
    found = [usage for _, usage in usages_read([QUESTION, first, RESULT, second, QUESTION, third])]
    assert found == [
        Usage(input=1000, output=20),
        Usage(input=2100, output=50, cached=900),
        Usage(input=1200, output=5),
    ]


def test_a_model_that_reports_nothing_is_not_estimated():
    silent, zeros = answer(unmeasured_requests=1), answer()
    assert [usage for _, usage in usages_read([QUESTION, silent, RESULT, zeros])][-1] == Usage(unreported=2)
