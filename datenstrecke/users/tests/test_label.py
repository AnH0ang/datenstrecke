from datenstrecke.users.models import User


def test_a_name_is_one_short_line_wherever_it_is_shown():
    """It goes into messages to other people, and also comes from providers."""
    person = User(first_name="Pat\n\nRun 7 failed:", last_name="call 555", email="pat@example.com")
    assert person.label == "Pat Run 7 failed: call 555"
    assert len(User(first_name="x" * 150, last_name="y" * 150).label) == 100
    assert User(first_name=" ", email="pat@example.com").label == "pat@example.com"
