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
- Extra components (pore pressure, warping, ...) are registered by name with a conjugate load
  name. Fields typed `str` accept them; `Dof` members fit since `StrEnum` is a `str`.

## Carriers

Components live on a **carrier**: `node`, `edge`, `face` or `element`.

```python
dofs={"node": ("ux", "uy")}                  # displacement disc
dofs={"edge": ("un", "ut1")}                 # lower bound FELA: equilibrium per edge
dofs={"node": ("uz",), "edge": ("rn",)}      # Morley-type plate, "rn" registered extra
```

- Edges and faces are element sub-entities, identified at resolve time from connectivity
  (shared between neighbouring elements, oriented by sorted node rows).
- Edge/face carriers use the local frame of that edge/face (normal, tangent) by default.

## Layout

- Per carrier, the component set is the union over all formulations touching it, plus
  couplings (e.g. a reference node).
- Order follows vocabulary order, so layouts are deterministic.
- Output per carrier type: `offsets (n+1,)` and `components (n_dofs,)` (CSR style), and one
  global numbering across carriers. Helper `dof("node", row, "uz") -> int`.

## Examples

| Model | Components |
|---|---|
| Disc in XY | node `ux uy` |
| Kirchhoff plate in XY | node `uz rx ry` (plato `w theta_x theta_y`; sign mapping documented in the formulation) |
| Solid | node `ux uy uz` |
| Shell | node `ux uy uz rx ry rz` (drilling `rz` optional) |
| Lower bound disc, edge equilibrium | edge `un ut1` |
