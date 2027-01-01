import pytest

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services.keeping import notebook_keep
from datenstrecke.notebooks.services.notebooks import notebook_create
from datenstrecke.notebooks.tests.factories import NotebookSessionFactory
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of, save
from datenstrecke.users.tests.factories import UserFactory

PATH = "notebooks/explore.py"


@pytest.fixture
def edited(shop, owner, tmp_path):
    """End a session in which somebody added a line to a notebook."""
    notebook_create(project=shop, branch="work", name="explore", dataset="", actor=owner)
    commit = repositories.commit_get(folder_of("shop"), "work").id
    text = repositories.file_read(folder_of("shop"), "work", PATH)[0]
    file = tmp_path / "session" / PATH
    file.parent.mkdir(parents=True)

    def end(user=owner, environment="work", line="# mine\n", meanwhile=None, **values):
        file.write_text(text + line)
        if meanwhile:
            save(shop, owner, text + meanwhile, path=PATH)
        session = NotebookSessionFactory(
            project=shop,
            owner=user,
            environment=environment,
            path=PATH,
            status=NotebookSession.Status.RUNNING,
            **values,
        )
        notebook_keep(session=session, folder=tmp_path / "session", commit=commit)
        session.refresh_from_db()
        return session

    return end


def test_changes_are_committed_when_a_session_ends(edited):
    session = edited()
    assert (session.status, session.error) == ("stopped", "")
    assert session.commit == repositories.commit_get(folder_of("shop"), "work").id
    assert repositories.file_read(folder_of("shop"), "work", PATH)[0].endswith("# mine\n")


def test_a_session_without_changes_makes_no_commit(edited):
    before = repositories.commit_get(folder_of("shop"), "work").id
    session = edited(line="")
    assert (session.status, session.commit, session.error) == ("stopped", "", "")
    assert repositories.commit_get(folder_of("shop"), "work").id == before


def test_a_conflict_goes_to_a_file_of_its_own(edited):
    session = edited(meanwhile="# theirs\n")
    assert repositories.file_read(folder_of("shop"), "work", PATH)[0].endswith("# theirs\n")
    copy = f"notebooks/explore_{str(session.id)[-6:]}.py"
    assert repositories.file_read(folder_of("shop"), "work", copy)[0].endswith("# mine\n")


def test_a_session_ends_although_its_branch_is_gone(shop, edited, monkeypatch):
    """Otherwise it would count as active for ever."""
    read = repositories.files_read

    def deleted_meanwhile(folder, commit):
        repositories.branch_delete(folder, "work")
        return read(folder, commit)

    monkeypatch.setattr(repositories, "files_read", deleted_meanwhile)
    session = edited()
    assert (session.status, session.commit) == ("stopped", "")
    assert session.error == "The changes were not saved: No branch or commit work"


def test_who_may_not_write_code_saves_nothing(shop, edited):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    assert edited(user=user).error == "The changes were not saved"
    assert edited(environment="prod").error == "The changes were not saved"


def test_whoever_made_the_token_stands_behind_the_commit(shop, owner, edited):
    session = edited(user=service_sign_in(shop, owner), token_maker=owner)
    commit = repositories.commit_get(folder_of("shop"), "work")
    assert (commit.id, commit.author, commit.committer) == (session.commit, "ci", owner.email)
