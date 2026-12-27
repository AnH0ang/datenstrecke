from datenstrecke.authentication.services import token_create, token_use


def test_an_expired_token_is_nobody(shop, owner):
    from datetime import timedelta

    from django.utils import timezone

    token, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read"], days=5)
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save()
    assert token_use(secret=secret) is None


def test_the_last_use_is_kept_to_the_minute(shop, owner, django_assert_num_queries):
    _, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read"], days=5)
    token = token_use(secret=secret)
    assert token is not None
    assert token.last_used_at is not None
    with django_assert_num_queries(1):
        again = token_use(secret=secret)
    assert again is not None
    assert again.last_used_at == token.last_used_at


def test_a_token_ends_with_its_owner(shop, owner):
    _, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read"], days=5)
    owner.is_active = False
    owner.save()
    assert token_use(secret=secret) is None
    assert token_use(secret="dst_unknown") is None
