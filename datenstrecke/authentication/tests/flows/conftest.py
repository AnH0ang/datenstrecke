import pytest
from django.db import connection

from datenstrecke.authentication.services import notices


@pytest.fixture
def told(monkeypatch, mailoutbox):
    """Who got a mail since the last call, and what it is about. Mails of `owner_tell` wait for a commit, which the call
    stands for."""
    monkeypatch.setattr(notices, "mail_later", lambda write, **values: write(**values))

    def read():
        while connection.run_on_commit:
            connection.run_on_commit.pop(0)[1]()
        found = [(mail.to[0], mail.subject) for mail in mailoutbox]
        mailoutbox.clear()
        return found

    return read
