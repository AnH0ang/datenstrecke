from datenstrecke.authentication.services import token_create, token_use


def test_an_expired_token_is_nobody(shop, owner):
    from datetime import timedelta

    from django.utils import timezone

    token, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read"], days=5)
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save()
    assert token_use(secret=secret) is None
