import pygit2

from datenstrecke.projects import repositories
from datenstrecke.projects.services.remotes import remote_push


def test_a_failure_is_shown_and_cleared(shop, monkeypatch):
    shop.remote_url = "https://git.example.com/shop"
    shop.save()

    def refuse(*args):
        raise pygit2.GitError("no route to the host")

    monkeypatch.setattr(repositories, "repository_push", refuse)
    remote_push(project=shop)
    shop.refresh_from_db()
    assert (shop.remote_error, shop.remote_synced_at) == ("no route to the host", None)
    monkeypatch.setattr(repositories, "repository_push", lambda *args: None)
    remote_push(project=shop)
    shop.refresh_from_db()
    assert (shop.remote_error, shop.remote_synced_at is None) == ("", False)
