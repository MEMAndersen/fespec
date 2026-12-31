"""Turn item targets into selectors, applying the plain-string shorthand rule.

The dim always comes from the spec and the registries, never from the mesh
(docs/10-mesh-link.md). Each function returns None when the dim cannot be fixed;
`validate` reports why.
"""

from fespec.registries import Registries
from fespec.spec.couplings import KinematicCoupling
from fespec.spec.domains import Domain, Overlay, Taper
from fespec.spec.loads import Load
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Plate
from fespec.spec.selectors import Selector, as_selector

__all__ = [
    "domain_selector",
    "holds_section_bars",
    "load_selector",
    "overlay_dims",
    "overlay_selector",
    "point_selector",
]


def domain_selector(domain: Domain, registries: Registries) -> Selector | None:
    """Selector of a domain; a plain string takes the formulation's dim."""
    if isinstance(domain.target, Selector):
        return domain.target
    if domain.formulation not in registries.formulations:
        return None
    return as_selector(domain.target, registries.formulations.get(domain.formulation).dim)


def holds_section_bars(domain: Domain, spec: ModelSpec, registries: Registries) -> bool:
    """Whether the bars in a domain belong to its section: it is a beam or a plate.

    False for discs and solids, whose elements are the hosts of the bars.
    """
    if domain.formulation not in registries.formulations:
        return False
    if registries.formulations.get(domain.formulation).dim == 1:
        return True
    name = domain.section.sections[0] if isinstance(domain.section, Taper) else domain.section
    return name is not None and isinstance(spec.sections.get(name), Plate)


def overlay_dims(overlay: Overlay, spec: ModelSpec, registries: Registries) -> set[int]:
    """Dims of the domains whose formulation accepts this overlay's kind."""
    dims: set[int] = set()
    for domain in spec.domains.values():
        if domain.formulation in registries.formulations:
            formulation = registries.formulations.get(domain.formulation)
            if overlay.kind in formulation.overlay_kinds:
                dims.add(formulation.dim)
    return dims


def overlay_selector(overlay: Overlay, spec: ModelSpec, registries: Registries) -> Selector | None:
    """Selector of an overlay; a plain string takes the dim of the accepting domains."""
    if isinstance(overlay.target, Selector):
        return overlay.target
    dims = overlay_dims(overlay, spec, registries)
    if len(dims) != 1:
        return None
    return as_selector(overlay.target, dims.pop())


def load_selector(load: Load) -> Selector:
    """Selector of a load; a plain string takes the dim of ``per``."""
    return as_selector(load.target, load.dim)


def point_selector(coupling: KinematicCoupling) -> Selector:
    """Selector of a kinematic coupling's point; a plain string means dim 0."""
    return as_selector(coupling.point, 0)
