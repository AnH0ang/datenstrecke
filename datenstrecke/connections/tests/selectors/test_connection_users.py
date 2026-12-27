from datenstrecke.connections.selectors import connection_users


def test_datasets_on_main_are_listed_by_connection(shop):
    assert connection_users(project=shop) == {"files": ["orders", "out"]}
