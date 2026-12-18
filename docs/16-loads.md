# 16 Loads and load cases

[Index](../README.md) | Prev: [domains](15-domains.md) | Next: [boundary-conditions](17-boundary-conditions.md)

## Load

```python
Load(
    target=Label("top", 1),
    components={"fy": -1.0},           # conjugate load names, see dofs
    distribution=Constant(),           # default
    frame=None,                        # name of a spec frame for fn ft1 ft2; None = global
    per="length",                      # Per enum; inferred from a Label target, required for a plain string
)
```

- `components` is a dict, not a fixed `(p, mx, my)` tuple. Formulation validates accepted names.
- `per` is redundant with target dim but stated explicitly; mismatch is an error. Catches
  "line load on a surface label".
- `frame="n"` naming a `Normal` frame lets pressure act normal to curved boundaries.
- Planned: local moments `mn mt1 mt2` in a frame, e.g. a bending moment along a skew or curved
  plate edge as `mt1` ([local rotations](impl/local-rotations.md)).

## Distributions

| Distribution | Data | Note |
|---|---|---|
| `Constant()` | none | |
| `LinearAlongPath(path_start, end)` | start point; `components` are start values, `end` the end values | port plato |
| `LinearField(origin, gradient)` | value = v * (1 + g . (x - x0)) | hydrostatic, wind |
| `Tabulated(...)` | later | |

Callables are not allowed (not serializable). Consumers may register more distributions.

## Body loads

`BodyLoad(target, components={"fz": -25.0})` or `SelfWeight(target, g=(0,0,-9.81))` which uses
material `density`. Self weight is common enough to be first class.

## Load cases

```python
LoadCase(
    scaled={...},      # dict[name, Load]; FELA: multiplied by load factor lambda; FESA: applied as is
    constant={...},    # dict[name, Load]; FELA: dead load, never scaled
)
```

Kept from plato (`SCALEABLE` / `NON_SCALEABLE`), moved from each load to the case so one
load definition can be reused in either role.

## Combinations

`Combination(factors={"LC1": 1.35, "LC2": 1.5})` resolves to one summed load set. FELA
combinations keep the scaled/constant split per term.

## Resolved form

Per case: equivalent nodal values are **not** computed here (needs shape functions). Resolve
gives, per load and element type, a `ResolvedLoad(name, case, factor, elements, values (m, k,
ncomp), components, per, frame)`: the distribution evaluated at every element node.
`elements` is an `ElementTable` on the shared mesh table (`element_type`, `rows` and
`connectivity` are read through it), and `values` is read only: a `Constant` load is a
broadcast view of one row, so it costs no memory per element. Point loads use `POINT1` elements. `LinearAlongPath` interior nodes
(`LINE3`) use the straight distance from the element start.

`ResolvedLoadCase(name, scaled, constant)`; a combination is one too, its loads carrying the
term factor. `model.loading(name=None)` returns a case or combination; with no name, the only
analysis' loading, else the only case.

Q6: `fespec.integrate.nodal_loads(model, loading=None)` is an optional reference integrator
(`load_vector(model, loads)` does the same for a chosen subset of loads, so a consumer can
integrate some loads itself)
(consistent loads, `POINT1 LINE2 LINE3 TRI3 TRI6`, core and frame components). It assumes a
Lagrange layout: a corner node maps to its vertex DOF, a midside node to its edge's single
slot. Not on the resolve path.

Mesh-stage checks: `load.component_missing` (a load node lies in no domain accepting the
component for the load's measure, see `load_components_by_per`), `frame.not_covering`, `path.*` (empty, branched, closed, disconnected, degenerate,
start).
