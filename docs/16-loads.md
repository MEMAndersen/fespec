# 16 Loads and load cases

[Index](../README.md) | Prev: [domains](15-domains.md) | Next: [boundary-conditions](17-boundary-conditions.md)

## Load

```python
Load(
    target=Group("top", 1),
    components={"fy": -1.0},           # conjugate load names, see dofs
    distribution=Constant(),           # how the value varies over the target
    frame="global",                    # or "local" (normal/tangent) for lines and surfaces
    per="length",                      # "point" | "length" | "area" | "volume", must match target dim
)
```

- `components` is a dict, not a fixed `(p, mx, my)` tuple. Formulation validates accepted names.
- `per` is redundant with target dim but stated explicitly; mismatch is an error. Catches
  "line load on a surface label".
- `frame="local"` lets pressure act normal to curved boundaries (shells, solids).

## Distributions

| Distribution | Data | Note |
|---|---|---|
| `Constant()` | none | |
| `LinearAlongPath(path_start, end_factor)` | start point, factor at end | port plato |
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
    fixed={...},       # dict[name, Load]; FELA: dead load, never scaled
)
```

Kept from plato (`SCALEABLE` / `NON_SCALEABLE`), moved from each load to the case so one
load definition can be reused in either role.

## Combinations

`Combination(factors={"LC1": 1.35, "LC2": 1.5})` resolves to one summed load set. FELA
combinations keep the scaled/fixed split per term.

## Resolved form

Per case: equivalent nodal values are **not** computed here (needs shape functions). Resolve
gives element rows, the distribution evaluated at element nodes, and the conjugate component
index. Consumers integrate. A reference integrator for linear Lagrange elements can be a helper.
