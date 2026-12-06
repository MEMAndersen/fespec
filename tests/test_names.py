import pytest

from fespec import SpecError
from fespec.spec.names import MAX_NAME_LENGTH, check_name, name_problem


@pytest.mark.parametrize("name", ["web", "LC 1", "disc.stress.tri6", "x" * MAX_NAME_LENGTH])
def test_valid_names(name: str):
    assert name_problem(name) is None
    assert check_name(name, what="name") == name


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("", "non-empty"),
        ("   ", "non-empty"),
        (" web", "whitespace"),
        ("web\t", "whitespace"),
        ("x" * (MAX_NAME_LENGTH + 1), "at most"),
        ("it's", "quotes"),
        ('say "hi"', "quotes"),
        ("a\rb", "newlines"),
        (3, "string"),
    ],
)
def test_invalid_names(name: object, reason: str):
    problem = name_problem(name)
    assert problem is not None
    assert reason in problem
    with pytest.raises(SpecError, match=f"Domain key {reason}|Domain key .*{reason}"):
        check_name(name, what="Domain key")
