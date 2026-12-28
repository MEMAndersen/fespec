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
Load.pressure(Label("top", 1), 0.4)    # normal to the edge or surface, into the material
```

- `components` is a dict, not a fixed `(p, mx, my)` tuple. Formulation validates accepted names.
- `per` is redundant with target dim but stated explicitly; mismatch is an error. Catches
  "line load on a surface label".
- `frame="n"` lets `fn ft1 ft2` act along the axes of a frame, e.g. an inclined force.
- Planned: local moments `mn mt1 mt2` in a frame, e.g. a bending moment along a skew or curved
  plate edge as `mt1` ([local rotations](impl/local-rotations.md)).

## Pressure

`Load.pressure(target, value, into=None)` is a load with the component `pressure`. It pushes into
the domain that the target bounds, along the normal of **each element**. The target may turn a
corner, and a pressure all the way round a body is in balance.

- Positive values push into the material, negative values pull.
- On a curve the value is a force per length. For a disc, it is the pressure on the edge times the
  thickness.
- Where domain elements lie on both sides, `into="<domain>"` names the one to push into. Otherwise it
  is an error (`pressure.side`), and so is a target that bounds no domain element, such as the area
  of a plate. Use `fz` there.
- It stands alone in its load: no other components and no `frame`.
- `LinearAlongPath(path_start, end={"pressure": ...})` gives water pressure along an edge.
- Resolve turns it into those of `fx fy fz` that the normals have, so a consumer needs nothing new.
  On `LINE3` and `TRI6` the normal is that of the curved element at each node. Other element types
  than `LINE2 LINE3 TRI3 TRI6` are an error (`pressure.element`).

A `fn` in a `Normal` frame is not a pressure: the frame has one normal per node, the average of the
elements that meet there. At a corner of 90 degrees it is 45 degrees off on both sides, and on a
coarse circle the load is noticeably off without a warning.

## Distributions

| Distribution | Data | Note |
|---|---|---|
| `Constant()` | none | |
| `LinearAlongPath(path_start, end)` | start point; `components` are start values, `end` the end values | plate line loads |
| `LinearField(origin, gradient)` | value = v * (1 + g . (x - x0)) | hydrostatic, wind |
| `Tabulated(...)` | later | |

Callables are not allowed (not serializable). Consumers may register more distributions.

## Self weight

`Load(target=Label("wall", 2), components={"gy": -1.0})` is the weight of the target, downwards along
`y`. The components `gx gy gz` are multiples of the self weight along each global axis. `{"gz": -1.0}`
is the weight in a model with `z` up, and `{"gx": 0.1, "gz": -1.0}` adds a tenth of it sideways.

- The target is a domain or a part of one, of the same dim. It may cover several domains, and each
  has its own weight.
- The size is `material.unit_weight` times what the section of the domain gives: the thickness of a
  disc or plate, the area of a beam (`Section.volume`). A solid needs no section.
- Resolve turns it into `fx fy fz`, one `ResolvedLoad` per domain and element type, so a consumer
  needs nothing new.
- It stands alone in its load: no other components, no `frame` and no distribution.
- Reinforcement is not added. Let `unit_weight` include it, as 25 kN/m3 does for concrete.
- Errors: `weight.material` without a `unit_weight`, `weight.section` where the domain has no
  thickness or area, and `weight.domain` for elements outside all domains.

## Load cases

```python
LoadCase(
    scaled={...},      # dict[name, Load]; FELA: multiplied by load factor lambda; FESA: applied as is
    constant={...},    # dict[name, Load]; FELA: dead load, never scaled
)
```

The split belongs to the case and not to each load, so one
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
component for the load's measure, see `load_components_by_per`), `pressure.side`, `pressure.element`, `pressure.plane`,
`frame.not_covering`, `path.*` (empty, branched, closed, disconnected, degenerate,
start).
