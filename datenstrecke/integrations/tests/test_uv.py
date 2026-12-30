import pytest

from datenstrecke.integrations.uv import problem_of

FAILS = "we can conclude that your project's requirements are unsatisfiable.\n"
SPLIT = "  cause: No solution found when resolving dependencies for split (markers: python_full_version >= '3.15')\n"
HINT = "\nhint: If you want to add the package regardless of the failed resolution, provide the `--frozen` flag\n"


@pytest.mark.parametrize(
    ("printed", "sentence"),
    [
        (
            f"error: Failed to add dependencies\n{SPLIT}  cause: Because nowhere was not found in the package registry "
            f"and your project depends on nowhere, {FAILS}{HINT}",
            "The package index has no package nowhere",
        ),
        (
            f"error: Failed to add dependencies\n{SPLIT}  cause: Because only humanize<=4.17.0 is available and your "
            f"project depends on humanize>=99, {FAILS}",
            "humanize has no version that is new enough. The newest one is 4.17.0",
        ),
        (
            "  cause: Because only datenstrecke[cloud]==0.3.0 is available and datenstrecke==0.3.0 depends on "
            "polars[database]>=2.2, we can conclude that all versions of datenstrecke[cloud] depend on polars>=2.2.\n"
            f"         And because your project depends on polars<1, {FAILS}",
            "This does not fit the other packages of the project: datenstrecke==0.3.0 needs polars[database]>=2.2",
        ),
        (
            "  cause: Because your project depends on base>=1 and all versions of old depend on base<1, we can "
            f"conclude that all versions of old and your project are incompatible.\n         And because … {FAILS}",
            "This does not fit the other packages of the project: old needs base<1",
        ),
        ("warning: The package `tiny` does not have an extra named `fast`\n", "The package has no extra fast"),
        ("error: Something new\n  cause: The moon is full\n", "The moon is full"),
        ("", "uv ended without a message"),
    ],
)
def test_the_reason_is_one_sentence(printed, sentence):
    assert problem_of(printed) == sentence
