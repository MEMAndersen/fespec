"""Small field checks shared by spec item constructors (D4: own fields only)."""

import math
import sys
from collections.abc import Mapping
from types import MappingProxyType

from fespec.errors import SpecError
from fespec.spec.names import name_problem

__all__ = [
    "JsonValue",
    "check_direction",
    "check_finite",
    "check_names",
    "check_positive",
    "check_vector",
    "freeze_map",
    "is_a",
]

_UNIT_TOL = 4 * sys.float_info.epsilon
"""Norms this close to 1 are left alone, so normalizing a stored vector changes nothing."""

type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
"""A value that JSON can hold; used for ``options``."""


def check_finite(value: object, *, what: str) -> float:
    """Return ``value`` as float if it is a finite real number."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        msg = f"{what} must be a finite number, got {value!r}"
        raise SpecError(msg)
    return float(value)


def check_positive(value: object, *, what: str, allow_zero: bool = False) -> float:
    """Return ``value`` as float if it is finite and positive (or zero if allowed)."""
    number = check_finite(value, what=what)
    if number < 0.0 or (number == 0.0 and not allow_zero):
        bound = ">= 0" if allow_zero else "> 0"
        msg = f"{what} must be {bound}, got {value!r}"
        raise SpecError(msg)
    return number


def check_vector(value: object, *, what: str) -> tuple[float, float, float]:
    """Return a 3-vector of floats; 2-sequences get ``z = 0``."""
    if not isinstance(value, tuple | list) or len(value) not in {2, 3}:  # pyright: ignore[reportUnknownArgumentType]
        msg = f"{what} must be a tuple of 2 or 3 numbers, got {value!r}"
        raise SpecError(msg)
    items: list[object] = list(value)  # pyright: ignore[reportUnknownArgumentType]
    numbers = [check_finite(v, what=what) for v in items]
    if len(numbers) == 2:
        numbers.append(0.0)
    return (numbers[0], numbers[1], numbers[2])


def check_direction(value: object, *, what: str) -> tuple[float, float, float]:
    """Return a 3-vector of any non-zero length as a unit vector."""
    vec = check_vector(value, what=what)
    norm = math.hypot(*vec)
    if norm == 0.0:
        msg = f"{what} must not be the zero vector"
        raise SpecError(msg)
    if abs(norm - 1.0) <= _UNIT_TOL:
        return vec  # already unit: dividing again can move the last bit, so a saved direction
        # would not read back equal
    return (vec[0] / norm, vec[1] / norm, vec[2] / norm)


def check_names(values: object, *, what: str) -> tuple[str, ...]:
    """Return ``values`` as a tuple of valid, unique names."""
    if isinstance(values, str) or not isinstance(values, tuple | list | frozenset | set):
        msg = f"{what} must be a tuple of names, got {values!r}"
        raise SpecError(msg)
    items: list[object] = list(values)  # pyright: ignore[reportUnknownArgumentType]
    for item in items:
        problem = name_problem(item)
        if problem is not None:
            msg = f"{what}: {problem}"
            raise SpecError(msg)
    names = tuple(str(v) for v in items)
    if len(set(names)) != len(names):
        msg = f"{what} has duplicates: {names!r}"
        raise SpecError(msg)
    return names


def freeze_map[K, V](value: Mapping[K, V], *, what: str) -> Mapping[K, V]:
    """Return a read-only copy of ``value``, preserving order."""
    if not is_a(value, Mapping):
        msg = f"{what} must be a mapping, got {type(value).__name__}"
        raise SpecError(msg)
    return MappingProxyType(dict(value))


def is_a(value: object, cls: type | tuple[type, ...]) -> bool:
    """Runtime type check for values the type checker already trusts (JSON, GUI input)."""
    return isinstance(value, cls)
