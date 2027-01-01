from django.urls import reverse

from datenstrecke.access.services.audit import audit_record


def test_a_list_goes_on_where_the_last_page_ended(shop, owner, client_of):
    for number in range(3):
        audit_record(actor=owner, operation=f"operation{number}", project="paged")
    client, seen = client_of(owner), []
    address = reverse("api:access:instance-audit-list", query={"search": "operation", "limit": 2})
    while address:
        page = client.get(address).json()
        seen.append([entry["operation"] for entry in page["results"]])
        address = page["next"]
    assert seen == [["operation2", "operation1"], ["operation0"]]
