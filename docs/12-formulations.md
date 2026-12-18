# 12 Formulations (element registry)

[Index](../README.md) | Prev: [dofs](11-dofs.md) | Next: [materials](13-materials.md)

A **formulation** is a named element family the consumer implements. The spec refers to it
by name; the registry holds its declaration. The library never runs element code.

## Declaration

```python
@dataclass(frozen=True)
class Formulation:
    name: str                          # "plate.kirchhoff.lb", "disc.stress.tri6"
    dim: int                           # topological dim of host elements: 1, 2, 3
    element_types: frozenset[ElementType]   # shapemesh types accepted
    dofs: Mapping[Carrier, Slots]            # per carrier: vertex/edge/face/cell, see dofs
    load_components: tuple[str, ...]   # accepted conjugate loads (usually from dofs)
    load_components_by_per: Mapping[Per, tuple[str, ...]] = {}   # narrower lists per measure
    section_kinds: frozenset[str]      # accepted section kinds, empty = none needed
    material_kinds: frozenset[str]     # accepted material kinds
    overlay_kinds: frozenset[str]      # accepted overlay kinds, e.g. smeared_reinforcement
    plane: Literal["xy", "any"] = "any"   # geometric requirement checked at resolve
    params: type | None = None         # optional per-domain options dataclass
```

## Registry

```python
formulations.register(f)            # by consumers, at import (D2)
formulations.get(name) -> Formulation
formulations.names()                # sorted, for GUIs and messages
```

- `formulations` is a `Registry[Formulation]`; registering the same name twice is a
  `RegistryError` unless `replace=True` (re-registering an equal object is a no-op).
- Unknown names give a `RegistryError` with close matches and all known names.
- Entry point group `fespec.formulations` is reconsidered in S8 (D2).
- The constructor checks its own fields: `element_types` match `dim`, carriers are valid for `dim` (edge needs dim >= 2, face dim 3),
  no duplicate components. `dofs` is stored in `Carrier` order. Empty `load_components`
  means the conjugates of the core `Dof` members declared.
- `load_components_by_per` narrows what a measure accepts. A plate takes `fz mx my` at
  points and on lines but only pressure on its area: `{Per.AREA: ("fz",)}`. Each list must
  be a subset of `load_components`; a measure not listed accepts all of them.
  `accepted_loads(per)` gives the list for one measure, used by validation
  (`component.unknown`) and the mesh-stage check (`load.component_missing`).
- The spec can be built and serialized without the registry. Validation needs it.

## Referring to a formulation

Spec fields are typed `str`. Two ways to write it, equal after construction:

```python
formulation="disc.stress.tri6"                 # plain string
formulation=recodean.Formulations.DISC_TRI6    # consumer StrEnum, autocompletes
```

Passing the `Formulation` object itself was dropped in S2: a `str | Formulation` field reads
back as a union everywhere, and the `StrEnum` already autocompletes.

Core cannot ship an enum of formulation names because consumers add them. Each consumer
should export a `StrEnum` of its names. See [authoring](03-authoring.md).

## Why names not classes

Spec stays plain data and JSON safe. ReCoDeAn stored classes (`TriElement`,
`FELAReinforcedConcretePlaneStress`) and had to map class names back on load.

## Analysis kinds

`AnalysisKind(name, formulations, options=None)` is registered in `registries.analyses`.
It lists the formulations it can run and its options dataclass.

## Analysis family

A formulation does not say FELA or FESA. The consumer decides which formulations it
supports per analysis type; [analysis](19-analysis.md) checks that.
