"""The top-level container (see docs/02-architecture.md)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from typing import Any, Literal

from fespec.errors import SpecError
from fespec.spec._checks import freeze_map
from fespec.spec.analysis import Analysis
from fespec.spec.couplings import Coupling
from fespec.spec.domains import Domain, Overlay
from fespec.spec.factors import PartialFactorSet
from fespec.spec.frames import Frame
from fespec.spec.loads import Combination, LoadCase
from fespec.spec.materials import Material
from fespec.spec.sections import Section
from fespec.spec.supports import Support

__all__ = ["COLLECTIONS", "Collection", "ModelSpec"]

type Collection = Literal[
    "materials",
    "sections",
    "domains",
    "overlays",
    "couplings",
    "frames",
    "supports",
    "load_cases",
    "combinations",
    "factors",
    "analyses",
]

COLLECTIONS: tuple[Collection, ...] = (
    "materials",
    "sections",
    "domains",
    "overlays",
    "couplings",
    "frames",
    "supports",
    "load_cases",
    "combinations",
    "factors",
    "analyses",
)
"""Collection field names, in document order."""

_ITEM_TYPES: dict[str, type] = {
    "materials": Material,
    "sections": Section,
    "domains": Domain,
    "overlays": Overlay,
    "couplings": Coupling,
    "frames": Frame,
    "supports": Support,
    "load_cases": LoadCase,
    "combinations": Combination,
    "factors": PartialFactorSet,
    "analyses": Analysis,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelSpec:
    """A complete model description: plain data, keyed by stable names (D3).

    The constructor only checks that each collection holds items of the right type. Names,
    cross references and registry kinds are checked by `fespec.validate` (D4), so an
    incomplete spec can exist, e.g. while a GUI edits it.

    Attributes:
        materials: Material name to material.
        sections: Section name to section.
        domains: Domain name to domain.
        overlays: Overlay name to overlay; applied in this order.
        couplings: Coupling name to coupling.
        frames: Frame name to frame.
        supports: Support name to support.
        load_cases: Load case name to case.
        combinations: Combination name to combination.
        factors: Partial factor set name to set; analyses refer to one by name.
        analyses: Analysis name to analysis.
        description: Free text.
    """

    materials: Mapping[str, Material] = field(default_factory=dict[str, Material])
    sections: Mapping[str, Section] = field(default_factory=dict[str, Section])
    domains: Mapping[str, Domain] = field(default_factory=dict[str, Domain])
    overlays: Mapping[str, Overlay] = field(default_factory=dict[str, Overlay])
    couplings: Mapping[str, Coupling] = field(default_factory=dict[str, Coupling])
    frames: Mapping[str, Frame] = field(default_factory=dict[str, Frame])
    supports: Mapping[str, Support] = field(default_factory=dict[str, Support])
    load_cases: Mapping[str, LoadCase] = field(default_factory=dict[str, LoadCase])
    combinations: Mapping[str, Combination] = field(default_factory=dict[str, Combination])
    factors: Mapping[str, PartialFactorSet] = field(default_factory=dict[str, PartialFactorSet])
    analyses: Mapping[str, Analysis] = field(default_factory=dict[str, Analysis])
    description: str = ""

    def __post_init__(self) -> None:
        for name in COLLECTIONS:
            items = freeze_map(getattr(self, name), what=f"ModelSpec.{name}")
            item_type = _ITEM_TYPES[name]
            for key, item in items.items():
                if not isinstance(item, item_type):
                    msg = (
                        f"ModelSpec.{name}[{key!r}] must be a {item_type.__name__}, "
                        f"got {type(item).__name__}"
                    )
                    raise SpecError(msg)
            object.__setattr__(self, name, items)

    def collection(self, name: Collection) -> Mapping[str, Any]:
        """Return one collection by field name."""
        return getattr(self, name)

    def with_(self, **changes: Any) -> "ModelSpec":
        """Return a copy with whole fields replaced, e.g. ``spec.with_(supports={})``."""
        known = {f.name for f in fields(self)}
        unknown = sorted(set(changes) - known)
        if unknown:
            msg = f"ModelSpec has no fields {unknown}"
            raise SpecError(msg)
        return replace(self, **changes)

    def with_item(self, collection: Collection, name: str, item: object) -> "ModelSpec":
        """Return a copy with ``item`` added or replaced under ``name`` (GUI edits, D6)."""
        items = dict(self.collection(collection))
        items[name] = item
        return replace(self, **{collection: items})

    def without_item(self, collection: Collection, name: str) -> "ModelSpec":
        """Return a copy without ``name``; references to it become validation errors."""
        items = dict(self.collection(collection))
        if name not in items:
            msg = f"ModelSpec.{collection} has no item {name!r}"
            raise SpecError(msg)
        del items[name]
        return replace(self, **{collection: items})
