from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.conftest import FLOW
from datenstrecke.projects.services.branches import branch_create, branch_merge
from datenstrecke.projects.tests.utils import CODE, PATH, save
from datenstrecke.users.tests.factories import UserFactory


def test_a_resolution_with_new_code_needs_the_scope_for_code(shop, owner, client_of):
    branch_create(project=shop, name="other")
    for branch, total, factor in (("work", "MAX", 2), ("other", "MIN", 3)):
        save(shop, owner, "x = 1\n" * factor, branch=branch, path="steps/a.py", base=None)
        save(shop, owner, FLOW.replace("SUM", total) + CODE.replace("* 2", f"* {factor}"), branch=branch)
    branch_merge(project=shop, branch="other", commit="other", actor=owner)
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")

    def resolve(factor, step):
        resolutions = {PATH: FLOW + CODE.replace("* 2", f"* {factor}"), "steps/a.py": step}
        address = reverse("api:projects:branch-update", args=["shop"])
        return client_of(user).post(address, {"branch": "work", "resolutions": resolutions}, format="json")

    refused = resolve(4, "x = 1\n" * 2)
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope code:write")
    assert resolve(3, "import os\n").status_code == 403
    # The code of either side is no new code.
    assert resolve(3, "x = 1\n" * 2).status_code == 200
