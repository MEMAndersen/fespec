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
    section_optional_for: frozenset[str] = frozenset()   # material kinds that may go without a section
    tapers: bool = False            # reads ResolvedDomain.section_at, so a section may vary
    bars_in_section: bool = False   # reads ResolvedModel.section_bars (beams and plates)
    material_kinds: frozenset[str]     # accepted material kinds
    overlay_kinds: frozenset[str]      # accepted overlay kinds, e.g. smeared_reinforcement
    plane: Literal["xy", "any"] = "any"   # geometric requirement checked at resolve
    params: type | None = None         # optional per-domain options dataclass
    traces: Mapping[str, str] = {}     # planned: trace space per action, see Traces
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

## Traces (planned)

Where two formulations meet on an interface, each tests equilibrium there with its own trace
functions. When both carry the same action (force in a direction, a moment) but with
different traces, a row tested from one side only silently forces that side's traction mode to
zero. Examples:
- A TRI6 weak disc next to a TRI3 strict lower-bound disc: the TRI6 midside rows are tested from
  one side only.
- A Specht plate (vertex rotations) next to the equilibrium plate (edge normal slopes): both carry
  the edge moment, through different components.

`traces` names the trace space per **action**, keyed by a core `Dof` name (`"uz"` is the force
along z, `"rx"` the moment about x). Values are free labels; two formulations are compatible on
an action when their labels are equal.

- **Default:** for every core component in `dofs`, the label is derived from the carriers that
  hold it, e.g. `"vertex"` or `"vertex+edge"`. Two formulations with the same slots therefore
  match. A TRI3 disc (`ux uy` on vertices) and a TRI6 disc (`ux uy` on vertices and edges) do not.
- **Explicit:** a formulation with consumer components (`wb wn0 wn1`) declares the actions they
  carry, e.g. the equilibrium plate `{"uz": "plate.eq.w", "rx": "plate.eq.slope", "ry":
  "plate.eq.slope"}` (its edge slopes carry the edge moment, about x and y globally). Explicit
  entries override the defaults per action.
- **One-sided actions are not mismatches.** An action only one side carries cannot be
  transmitted by the other side, so the one-sided rows are physically right. A disc joined to a
  plate in 3D shares `ux uy uz`; the plate's `rx ry` are tested from the plate side only, and the
  disc carries no moment.

The resolve-stage check `interface.trace_mismatch` ([validation](20-validation.md)) uses
this. The fix it points to is a `tie` coupling ([couplings](18-couplings.md)), or a pair of
compatible formulations. Not every pair has to be compatible: an incompatible pair with no tie
is an error, not something fespec tries to repair.

## Referring to a formulation

Spec fields are typed `str`. Two ways to write it, equal after construction:

```python
formulation="disc.stress.tri6"                 # plain string
formulation=rc.Formulations.DISC_TRI6          # consumer StrEnum, autocompletes
```

Passing the `Formulation` object itself was dropped in S2: a `str | Formulation` field reads
back as a union everywhere, and the `StrEnum` already autocompletes.

Core cannot ship an enum of formulation names because consumers add them. Each consumer
should export a `StrEnum` of its names. See [authoring](03-authoring.md).

## Why names not classes

Spec stays plain data and JSON safe. A spec that stores classes has to
map class names back on load, and breaks when a class is renamed.

## Analysis kinds

`AnalysisKind(name, formulations, options=None)` is registered in `registries.analyses`.
It lists the formulations it can run and its options dataclass.

## Analysis family

A formulation does not say FELA or FESA. The consumer decides which formulations it
supports per analysis type; [analysis](19-analysis.md) checks that.
