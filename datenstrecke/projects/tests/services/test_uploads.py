import unicodedata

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


@pytest.mark.parametrize("name", ["Umsätze 2026 (1).csv", "1. Quartal_Müller & Söhne.xlsx"])
def test_names_can_be_written_in_any_language(project, name):
    # As a Mac sends it, with the dots of ä as a sign of their own.
    sent = SimpleUploadedFile(unicodedata.normalize("NFD", name), b"id\n1\n")
    assert upload_create(project=project, file=sent) == name


@pytest.mark.parametrize("name", ["a*.csv", "a[1].csv", "${env}.csv", "a?.csv", " a.csv"])
def test_a_name_is_no_pattern(project, name):
    with pytest.raises(ApplicationError, match="not a valid file name"):
        upload_create(project=project, file=SimpleUploadedFile(name, b""))


def test_names_are_checked(project):
    with pytest.raises(ApplicationError, match="not a valid file name"):
        upload_create(project=project, file=SimpleUploadedFile(".env", b""))
    with pytest.raises(ApplicationError, match="No file"):
        upload_delete(project=project, name="../orders.csv")
