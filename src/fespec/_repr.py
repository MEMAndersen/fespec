"""Short reprs for objects that hold numpy arrays (docs/21-resolved-model.md, Repr).

A default dataclass repr prints every array in full, so a small model fills the screen. Here
an array prints as its dtype and shape, e.g. ``int64[72, 6]``; a mapping prints as a plain
dict; a string enum prints as its value and any other enum as its member name.
"""

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any, cast

import numpy as np

__all__ = ["array_repr", "compact_repr", "value_repr"]


def array_repr(array: np.ndarray[Any, np.dtype[Any]]) -> str:
    """``dtype[shape]`` of an array, e.g. ``float64[198, 3]``."""
    return f"{array.dtype}[{', '.join(str(n) for n in array.shape)}]"


def value_repr(value: object) -> str:
    """Repr of one value: arrays as dtype and shape, containers element by element."""
    if isinstance(value, np.ndarray):
        return array_repr(cast("np.ndarray[Any, np.dtype[Any]]", value))
    if isinstance(value, str):
        return repr(str(value))  # plain text, and a StrEnum as its value
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, Mapping):
        mapping = cast("Mapping[object, object]", value)
        items = ", ".join(f"{value_repr(k)}: {value_repr(v)}" for k, v in mapping.items())
        return "{" + items + "}"
    if isinstance(value, tuple):
        parts = [value_repr(v) for v in cast("tuple[object, ...]", value)]
        return "(" + ", ".join(parts) + ("," if len(parts) == 1 else "") + ")"
    return repr(value)


def compact_repr(obj: object) -> str:
    """Dataclass repr with every field through `value_repr`; fields with ``repr=False`` skipped.

    Call it from ``__repr__`` of a dataclass declared with ``repr=False``.

    Raises:
        TypeError: If ``obj`` is not a dataclass instance.
    """
    if not is_dataclass(obj):
        msg = f"{type(obj).__name__} is not a dataclass"
        raise TypeError(msg)
    parts = [f"{f.name}={value_repr(getattr(obj, f.name))}" for f in fields(obj) if f.repr]
    return f"{type(obj).__name__}({', '.join(parts)})"
