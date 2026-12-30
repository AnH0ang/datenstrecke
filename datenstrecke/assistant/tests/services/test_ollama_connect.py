from django.core.management import call_command

from datenstrecke.projects.services.projects import project_create


def connected(project):
    return [(model.name, model.config, model.sees_rows) for model in project.language_models.all()]


def test_old_and_new_projects_get_the_model(server, shop, owner, settings):
    settings.OLLAMA_MODEL, settings.OLLAMA_URL = "qwen3.5:2b", "http://ollama:11434/v1"
    call_command("setup")
    expected = [("ollama", {"model": "qwen3.5:2b", "base_url": "http://ollama:11434/v1"}, True)]
    assert connected(shop) == expected
    assert connected(project_create(slug="other", actor=owner)) == expected


def test_what_somebody_changed_stays(shop, settings):
    settings.OLLAMA_MODEL, settings.OLLAMA_URL = "qwen3.5:2b", "http://ollama:11434/v1"
    call_command("setup")
    shop.language_models.update(sees_rows=False)
    call_command("setup")
    assert connected(shop) == [("ollama", {"model": "qwen3.5:2b", "base_url": "http://ollama:11434/v1"}, False)]


def test_without_ollama_a_project_starts_without_a_model(server, shop, owner):
    call_command("setup")
    assert connected(shop) == []
    assert connected(project_create(slug="other", actor=owner)) == []


def test_a_list_of_allowed_hosts_does_not_have_to_name_it(server, shop, owner, settings):
    settings.OLLAMA_MODEL, settings.OLLAMA_URL = "qwen3.5:2b", "http://ollama:11434/v1"
    settings.LANGUAGE_MODEL_HOSTS = ["api.openai.com"]
    call_command("setup")
    assert len(connected(shop)) == 1
    assert len(connected(project_create(slug="other", actor=owner))) == 1
