from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.services.audit import audit_record


def test_what_a_request_names_is_cut_to_what_fits(owner):
    entry = audit_record(
        actor=owner, operation="x", project="p" * 80, environment="e" * 200, target="t" * 400, request_id="r" * 80
    )
    entry.refresh_from_db()
    assert [len(value) for value in (entry.project, entry.environment, entry.target, entry.request_id)] == [
        64,
        128,
        300,
        64,
    ]


def test_a_long_name_does_not_break_the_request(owner, client_of):
    response = client_of(owner).post(reverse("api:projects:project-sync", args=["a" * 65]))
    assert response.status_code == 404
    entry = AuditEntry.objects.latest("id")
    assert (entry.operation, entry.outcome) == ("project_sync", "failed")
