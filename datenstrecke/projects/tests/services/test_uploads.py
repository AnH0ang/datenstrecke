import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors.uploads import upload_list
from datenstrecke.projects.services.uploads import upload_create, upload_delete
from datenstrecke.projects.tests.factories import ProjectFactory


@pytest.fixture
def project(db, server):
    return ProjectFactory()


def test_a_file_comes_and_goes(project):
    assert upload_list(project=project) == []
    assert upload_create(project=project, file=SimpleUploadedFile("orders.csv", b"id\n1\n")) == "orders.csv"
    assert [(file.name, file.size) for file in upload_list(project=project)] == [("orders.csv", 5)]
    upload_delete(project=project, name="orders.csv")
    assert upload_list(project=project) == []


def test_names_are_checked(project):
    with pytest.raises(ApplicationError, match="not a valid file name"):
        upload_create(project=project, file=SimpleUploadedFile(".env", b""))
    with pytest.raises(ApplicationError, match="No file"):
        upload_delete(project=project, name="../orders.csv")
