"""Local axes of beam elements (see docs/14-sections.md)."""

from typing import Literal

import numpy as np
import numpy.typing as npt

from fespec.resolve.mesh_index import FloatArray, frozen
from fespec.spec.sections import BeamSection

__all__ = ["PARALLEL_TOL", "beam_axes", "parallel_to_up"]

PARALLEL_TOL = 1e-3
"""Sine of the angle below which a beam counts as parallel to a direction (0.06 degrees)."""
_X: FloatArray = np.array([1.0, 0.0, 0.0])
_Y: FloatArray = np.array([0.0, 1.0, 0.0])
_Z: FloatArray = np.array([0.0, 0.0, 1.0])


def beam_axes(
    coordinates: FloatArray, section: BeamSection, *, plane: Literal["xy", "any"] = "any"
) -> FloatArray:
    """Unit axes ``x y z`` of every beam element, as the rows of ``(m, 3, 3)``.

    ``x`` runs from the first node to the second. ``z`` is the direction of the section's height:
    ``section.up``, less its part along the beam. ``y = z x x`` completes the frame.

    Without ``up``, ``z`` points to global ``z``, and for a beam along that axis to global ``x``. In
    a plane model (``plane="xy"``) the height lies in the plane instead: ``z`` points to global
    ``y``, and for a beam along that axis to global ``x``. So the top of a section does not depend
    on the order of the nodes.

    Args:
        coordinates: ``(m, k, 3)`` node coordinates, the two ends first
            (`ElementTable.coordinates`).
        section: The section of the beams.
        plane: ``Formulation.plane`` of their formulation.

    Raises:
        ValueError: If ``section.up`` runs along a beam. `resolve` reports this as ``section.up``.
    """
    x = _along(coordinates)
    if section.up is not None:
        if np.any(parallel_to_up(coordinates, section)):
            msg = f"up {section.up} runs along a beam"
            raise ValueError(msg)
        up: FloatArray = np.broadcast_to(np.array(section.up), x.shape)
    else:
        first = _Y if plane == "xy" else _Z
        up = np.where(_parallel(x, first)[:, None], _X, first)
    z = up - np.sum(up * x, axis=1, keepdims=True) * x
    z /= np.linalg.norm(z, axis=1, keepdims=True)
    return frozen(np.stack([x, np.cross(z, x), z], axis=1))


def parallel_to_up(coordinates: FloatArray, section: BeamSection) -> npt.NDArray[np.bool_]:
    """``(m,)`` whether ``section.up`` runs along each beam; False without ``up``."""
    if section.up is None:
        return np.zeros(len(coordinates), dtype=np.bool_)
    up: FloatArray = np.array(section.up)
    return _parallel(_along(coordinates), up / np.linalg.norm(up))


def _along(coordinates: FloatArray) -> FloatArray:
    x = coordinates[:, 1] - coordinates[:, 0]
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def _parallel(x: FloatArray, direction: FloatArray) -> npt.NDArray[np.bool_]:
    return np.linalg.norm(np.cross(x, direction), axis=1) < PARALLEL_TOL
