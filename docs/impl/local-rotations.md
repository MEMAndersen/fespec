# Local rotations `rn rt1 rt2`

[Plan](README.md) | [Later](s8-later.md)

Plan only; to be reviewed before building. Not numbered yet: a small stage that can go
before or after S10. Asked for while checking how plato's Specht plate could hold the slope
across a skew edge.

## Why

fespec has local translations `un ut1 ut2` (conjugates `fn ft1 ft2`), but rotations are global
only (`rx ry rz`). A plate whose rotations are global vertex components (plato's Specht
triangle) therefore cannot:

- hold only the slope across an edge that is not along x or y (a skew symmetry line, or a
  "normal slope" support on a skew or curved edge), and
- take an applied edge moment given as "bending moment on this edge" on a skew or curved edge.
  Straight edges work today only if the user writes the global `mx my` by hand.

Both are the rotational half of what `un ut1 ut2` and `fn ft1 ft2` already do for
translations. Adding them reuses frames, `Projection` and the frame rotation in
`fespec.integrate` as they are.

## Vocabulary

```python
class Dof(StrEnum):
    ...
    UN = "un"; UT1 = "ut1"; UT2 = "ut2"   # existing, conjugate fn ft1 ft2
    RN = "rn"; RT1 = "rt1"; RT2 = "rt2"   # new: rotations about un ut1 ut2, conjugate mn mt1 mt2

class LoadComp(StrEnum):
    ...
    FN = "fn"; FT1 = "ft1"; FT2 = "ft2"   # existing
    MN = "mn"; MT1 = "mt1"; MT2 = "mt2"   # new
```

- New members go after `UT2`/`FT2`, so the existing layout order and `CONJUGATE` pairing stay
  the same (layouts follow vocabulary order, [dofs](../11-dofs.md#layout)).
- `rn rt1 rt2` are right-handed rotations about the frame axes `un ut1 ut2`, the same rule
  as `rx ry rz` about `x y z`. They need a frame wherever `un ut1 ut2` do:
  - vertices need one;
  - edges and faces carry their own canonical axes.

  They join `LOCAL_COMPONENTS`, so `frame.required` covers them, and they are kept out of
  kinematic couplings like the local translations.

## Sign convention for plates (document it, do not hide it)

For an edge in the XY plane, the axes are `(un, ut1, ut2) = (tangent turned clockwise, tangent,
+z)`, right-handed. A rotation `rt1` about the tangent lifts the `-un` side:

```
w_,n = -rt1          (n = un)
```

The plate bending moment on an edge `M_nn` does work with `w_,n`. It is therefore conjugate to
`-rt1`, so an applied bending moment `M_nn` per length is `mt1 = -M_nn` when `un` is the
outward normal. `rn` (rotation about the normal) is the twisting rotation. On a Kirchhoff plate
it is `w_,t`, which `w` already determines along a supported edge.

This is the trap that came up during planning: the "normal moment" of plate theory is the
moment **about the tangent**, not about `un`. The docs and the plate helpers in consumers must
say so. fespec stays neutral and names rotations by their axis only. A consumer helper turns
the plate quantities into these components with the right sign: plato would add
`normal_slope(target, frame)` and `edge_moment(target, value, frame)`.

## Supports

- `Support(target, restrained=("rt1",), frame="edge_n")` on entities whose layout has global
  `rx ry rz` resolves to a `Projection`, exactly like `un` on global `ux uy uz`
  ([boundary-conditions](../17-boundary-conditions.md#rules)):
  - one row per entity slot, `sum_k directions[i, k] * u[dofs[i, k]] = values[i]`;
  - `dofs` holds the global `rx ry rz` DOFs instead of `ux uy uz`;
  - `directions` is the frame axis;
  - where a direction component is zero (an XY-plane edge axis has no z part), no `rz` DOF is
    needed. A plate without `rz` therefore works.
- `Projection` needs no new field: `component` already says which component it is, and the row
  form is the same. Its docstring changes from "`ux uy uz`" to "the global triple of the
  component (`ux uy uz` for `un ut1 ut2`, `rx ry rz` for `rn rt1 rt2`)".
- Where the layout itself has `rn rt1 rt2` (an edge slot declared with them), they are
  restrained directly, with the canonical sign for prescribed values, as for `un` (Q13).
- New preset `Support.symmetry_in(target, frame)`: restrains `un rt1 rt2`, `skip_missing=True`.
  This is the frame version of `Support.symmetry(t, "x")`, which restrains `ux ry rz`. On a
  plate edge with a curve `Normal` frame it holds `rt1` only, because `un` and `rz` are not
  carried: the slope across the line is zero.
- `skip_missing` must also skip a projection whose direction needs a global component the
  entity lacks, e.g. `rt2 = +z` on a plate without `rz`. This is what `_project` already does
  for translations; the plan adds a test for it.

## Loads

- `mn mt1 mt2` need a frame, as `fn ft1 ft2` do; `frame.required` covers them.
- `fespec.integrate.load_vector`: `_LOCAL` gets the moment components. Each one is rotated
  with the frame axes onto `rx ry rz` (`_GLOBAL_R`), as forces are rotated onto `ux uy uz`
  today. A zero axis component needs no DOF.
- Formulations accept them through `load_components` like any other name; a plate lists
  `mn mt1 mt2` per point and length. Q17 decides whether that should be implicit.
- `LinearAlongPath` with `mt1` along a curved edge works as for `fn` (per-node frame axes).

## Implementation steps

1. `kinematics.py`: the six new members; `CONJUGATE`/`DOF_OF` follow.
2. `validation/spec_rules.py`: extend `LOCAL_COMPONENTS`.
3. `registry.py`: the edge/face check for local components on carriers (`un/ut1/ut2 on edges
   need ...`) covers `rn rt1 rt2` too.
4. `resolve/supports.py`: `_LOCAL_AXIS` gets the rotations. `_GLOBAL` becomes a per-component
   triple (`ux uy uz` or `rx ry rz`). `_project`, `_canonical_sign` and `_apply` use the
   triple.
5. `spec/supports.py`: `Support.symmetry_in`.
6. `integrate.py`: moment rotation in `_add`.
7. Docs: [dofs](../11-dofs.md), [loads](../16-loads.md),
   [boundary-conditions](../17-boundary-conditions.md), [resolved-model](../21-resolved-model.md)
   (Projection). Move the "planned" notes to current text.
8. JSON: no new fields or kinds. Component names are strings, so the format version stays.
   An older reader sees an unknown component at validation, not a misread file. Confirm this
   at the pause.

## Tests

- Vocabulary: conjugates, order unchanged for the existing members.
- Validation: `frame.required` for `rt1` and `mt1` without a frame; `rt1` in a kinematic
  coupling is `component.unknown`.
- Supports:
  - `rt1` on a skew XY edge of a plate (`uz rx ry` on vertices) gives one projection row per
    vertex, with direction `(t_x, t_y, 0)` and `rz` not needed;
  - `symmetry_in` on the same edge skips `un` and `rt2` and holds `rt1`;
  - `rt1` on vertices without a frame is an error.
- Loads: constant `mt1` on a straight skew edge sums to the global `mx my` of `-M_nn` times
  the edge length along the tangent; on a curved path it follows the per-node frame.

## Reference check

Quarter of a simply supported square plate (exact load 4.8 for the
[plato](https://github.com/MEMAndersen/plato) test case), rotated by 30 deg. Two edges are
simply supported and the two symmetry edges use `Support.symmetry_in` with a `Normal` frame.
plato's Specht load factor must match the axis-aligned model with `Support.symmetry(t, "x")`
and `"y"`: to solver tolerance when the mesh is the same mesh rotated (node coordinates
rotated), and within the mesh difference when the rotated geometry is meshed again. This test
lives in plato. In fespec, the support rows of the rotated model match the
axis-aligned rows rotated by 30 deg.

## Out of scope

- Shell drilling (`rn` on a face) is allowed by the vocabulary, but no reference case needs it
  yet.
- Kinematic couplings with local components.
- Rewriting plato's equilibrium element edge slots (`wn0 wn1`) as `rt1` slots (Q18).
