# 11 Kinematic components (DOFs)

[Index](../README.md) | Prev: [mesh-link](10-mesh-link.md) | Next: [formulations](12-formulations.md)

The core must not hard-wire `(w, theta_x, theta_y)` like plato does. Instead a small
vocabulary of **kinematic components**, and each formulation declares which it uses and
where they live.

## What a component means

A kinematic component is a generalized displacement paired with a conjugate load
(`ux` with `fx`). The pairing is the same in every analysis family; only the role differs:

| Formulation | Role of a component |
|---|---|
| Displacement FE (elastic, FESA) | unknown |
| Stress-based FELA lower bound / FESA (ReCoDeAn) | label of an equilibrium row (virtual displacement) |
| FELA upper bound | velocity unknown |

Stress variables, material-point unknowns and other internal variables belong to the
formulation and never appear in the spec. "DOF" in these docs means kinematic component.

## Vocabulary

`StrEnum`, so it autocompletes and serializes as plain strings:

```python
class Dof(StrEnum):
    UX = "ux"; UY = "uy"; UZ = "uz"      # conjugate fx fy fz
    RX = "rx"; RY = "ry"; RZ = "rz"      # conjugate mx my mz
    UN = "un"; UT1 = "ut1"; UT2 = "ut2"  # in a local frame, conjugate fn ft1 ft2
```

- `un ut1 ut2` are only valid together with a frame (see
  [boundary-conditions](17-boundary-conditions.md#frames)), e.g. a normal frame on a surface.
- Planned: local rotations `rn rt1 rt2` about `un ut1 ut2` (conjugate `mn mt1 mt2`), with the
  same frame rules. On a plate edge, the slope across the edge is `w_,n = -rt1`
  ([local rotations](impl/local-rotations.md)).
- Extra components (pore pressure, warping, ...) are registered by name with a conjugate load
  name. Fields typed `str` accept them; `Dof` members fit since `StrEnum` is a `str`.

## Carriers

Components live on mesh **entities** (the Basix/FEniCS model). The carrier says which:

| Carrier | Entity | Allowed for formulation dim |
|---|---|---|
| `vertex` | corner node of an element | 1, 2, 3 |
| `edge` | element edge, shared by neighbours; a line element is itself an edge | 1, 2, 3 |
| `face` | triangle face, shared by neighbours; a triangle is itself a face | 2, 3 |
| `cell` | the element itself, not shared | 1, 2, 3 |

A bar (dim 1) with `edge` slots shares them with the surface elements whose edge it lies on;
this is what makes a bar meshed into its host ([couplings](18-couplings.md)) share its midside
DOFs with a TRI6 host. Face carriers are tabulated for triangles (TRI, TET) only.

Each carrier holds `Slots(*components, count=1)`: every entity of that carrier gets `count`
slots, each with the same components. All slots are shared by the elements meeting at the
entity (one DOF, not one per side).

```python
dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY)}                            # TRI3 disc
dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY), Carrier.EDGE: Slots(Dof.UX, Dof.UY)}  # TRI6 disc
dofs={Carrier.EDGE: Slots(Dof.UN, Dof.UT1, count=2)}                    # strict lower bound TRI3
dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ), Carrier.FACE: Slots(Dof.UN)}  # TET4 normal traction
dofs={Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY)}                    # plato Specht plate
dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY), Carrier.CELL: Slots(Dof.UX, Dof.UY)}  # bubble node
```

- **Higher-order nodes are geometry only.** A TRI6 midside node is not a DOF carrier; the
  edge slot is, and it maps one to one to the midside node. This is what lets corner and
  midside nodes carry different components.
- **Canonical orientation.** fespec fixes it from global vertex rows, so neighbours agree
  without talking to each other:
  - edge `(a, b)` with `a < b`: tangent `ut1` from `a` to `b`. In a 2D formulation the
    normal `un` is the tangent turned clockwise about +z, so `(un, ut1, ez)` is
    right-handed.
  - face `(a, b, c)`, sorted ascending for triangles (quads: start at the smallest vertex,
    go towards the smaller neighbour): normal `un` along `(b - a) x (c - a)`, `ut1` from `a`
    to `b`, `ut2 = un x ut1`.
  - slots on one entity are ordered along this orientation (edge: from `a` to `b`).
- `un ut1 ut2` on edge and face carriers use that orientation and need no frame. On vertices
  they still need a frame ([boundary-conditions](17-boundary-conditions.md#frames)).
- Edges and faces are built in resolve from element connectivity
  ([Q11](41-open-questions.md)); each element table gets its entity rows and orientation
  flags so the consumer can map local to global.

Scope guard: four carriers, equal slots, shared DOFs, one orientation rule. No per element
type patterns and no per-side copies.

## Layout

- Per carrier and entity, the component set is the union over the formulations touching it,
  plus couplings (e.g. a reference vertex). `count` must agree between formulations sharing
  an entity.
- Components follow vocabulary order, so layouts are deterministic.
- Numbering: carrier by carrier (vertices, edges, faces, cells), entity by entity, slot by
  slot, component by component. Consumers renumber if they need bandwidth.
- Helpers `layout.dof(Carrier.EDGE, edge_row, "un", slot=1) -> int` and
  `layout.dofs(carrier, rows, comp) -> (m, max_count)` (-1 where missing). Entity tables and
  per-element entity rows live in `ResolvedModel.topology` ([resolved-model](21-resolved-model.md)).

## Examples

| Model | Components |
|---|---|
| Disc TRI3 in XY | vertex `ux uy` |
| Disc TRI6 in XY | vertex `ux uy`, edge `ux uy` |
| Kirchhoff plate in XY | vertex `uz rx ry` (plato `w theta_x theta_y`; sign mapping documented in the formulation) |
| Solid TET10 | vertex `ux uy uz`, edge `ux uy uz` |
| Shell | vertex `ux uy uz rx ry rz` (drilling `rz` optional) |
| Strict lower bound disc TRI3 | edge `un ut1`, count 2 |
| Normal traction TET4 | vertex `ux uy uz`, face `un` |
