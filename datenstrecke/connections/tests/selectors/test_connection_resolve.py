from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.connections.services import connection_set

S3 = {"type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": "hush"}


def test_payloads_hold_no_secrets(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    bindings, secrets = connection_resolve(project=shop, environment="prod")
    assert "hush" not in str(bindings)
    assert secrets == {"DATENSTRECKE_SECRET_LAKE_SECRET_ACCESS_KEY": "hush"}


def test_a_branch_has_no_prod_binding(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    bindings, secrets = connection_resolve(project=shop, environment="work")
    assert "lake" not in bindings
    assert secrets == {}
