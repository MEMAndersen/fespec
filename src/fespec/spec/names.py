"""Rules for names: item keys, mesh labels and registered kinds.

The rules match shapemesh labels, so any shapemesh label is a valid name, except that
fespec rejects surrounding whitespace instead of stripping it (a dict key must not change).
"""

from fespec.errors import SpecError

__all__ = ["MAX_NAME_LENGTH", "check_name", "name_problem"]

MAX_NAME_LENGTH = 127
_FORBIDDEN = frozenset("\"'\n\r")


def name_problem(name: object) -> str | None:
    """Return why ``name`` is not a valid name, or None if it is.

    Used by ``validate()`` to turn bad dict keys into issues instead of exceptions.
    """
    if not isinstance(name, str):
        return f"must be a string, got {type(name).__name__}"
    if not name.strip():
        return "must be non-empty"
    if name != name.strip():
        return f"must not start or end with whitespace: {name!r}"
    if len(name) > MAX_NAME_LENGTH:
        return f"must be at most {MAX_NAME_LENGTH} characters"
    if _FORBIDDEN.intersection(name):
        return f"must not contain quotes or newlines: {name!r}"
    return None


def check_name(name: object, *, what: str) -> str:
    """Return ``name`` if valid, otherwise raise `SpecError`.

    Args:
        name: The value to check.
        what: Field description for the message, e.g. ``"Label.name"``.

    Raises:
        SpecError: If the name breaks a rule.
    """
    problem = name_problem(name)
    if problem is not None or not isinstance(name, str):
        msg = f"{what} {problem}"
        raise SpecError(msg)
    return name
