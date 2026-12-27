from datenstrecke.assistant.services.language_models import language_model_test


def test_a_model_without_tools_does_not_suit_the_assistant(gpt, speaks):
    async def talks(messages, info):
        yield "datenstrecke"

    speaks(talks)
    assert "does not use tools" in language_model_test(language_model=gpt).error
    gpt.refresh_from_db()
    assert gpt.tested_at
    assert "does not use tools" in gpt.test_error
