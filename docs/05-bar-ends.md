# 05 Modelling notes: bar ends

[Index](../README.md) | Prev: [tooling](04-tooling.md) | Next: [mesh-link](10-mesh-link.md)

Which end to give an embedded bar, and what the choice does to the model. The fields are described
in [couplings](18-couplings.md#embedded-bars).

In all of this `F = sigma * total_area` is the bar force at the tip and `(ex, ey)` the direction of
the bar there.

## Which end

| The real bar | Model it as |
|---|---|
| Stops in the concrete without a hook | `BarEnd.FREE` |
| Has a hook, loop or welded cross bar | `BarEnd.ANCHORED` |
| Goes on past a support | `BarEnd.ANCHORED` |
| Crosses a symmetry line | `BarEnd.ANCHORED`; see [below](#symmetry-lines) for a skewed bar |
| Goes on into a part that is modelled as a rigid point (joint, column, section forces) | `Continued(coupling)` |
| Ends in a plate | `Continued(coupling)`, with a kinematic coupling that ties the loaded face to a point |

## Where the bar force goes

| End | Force on the host at the tip | Force on the coupling point |
|---|---|---|
| Free | none, `sigma = 0` | none |
| Anchored | `F` | none, except through a coupled edge |
| Continued | none | `F`, and its moment about the point |

- **Free.** The stress builds up over the bond length. With a bond without limit that length is
  about one element, so a free end then says little; give a bond strength if the length matters.
- **Anchored on a support.** The part of `F` in a held direction goes into the reaction.
- **Anchored elsewhere.** `F` is a point force on the concrete. It is spread over about one
  element, so the stresses there depend on the mesh size, and weak concrete can limit the bar
  stress.
- **Continued.** `F` never enters the host at the tip. The loads and supports on the point, and
  the coupled edge, balance it.

## A skewed bar at an edge

Take a vertical edge that is held in `ux` only, and a bar that meets it at an angle.

- **Free:** no force. fespec warns (`coupling.free_end`), because the bar pulls in x and x is held.
- **Anchored:** `F * ex` goes into the reaction. Nothing holds the edge in y, so `F * ey` is a point
  force along the edge that the concrete has to carry.
- **Continued:** both parts go to the point. If the point is held in x only, `F * ey` goes back to
  the concrete through the coupled edge, spread over the whole edge.

## Loaded edges

Take an edge with a line load and no coupling. The host nodes at the tip have an equilibrium
equation of their own, so the end matters:

- **Anchored.** The load on the edge equals the stress of the concrete plus `F` at the tip. The bar
  takes part of the load straight from the edge, but how much depends on the mesh size, because `F`
  is a point force.
- **Continued.** The load on the edge equals the stress of the concrete alone. `F` equals the load
  on the coupling point: without a load or support there, `F = 0` and the bar acts as a free one.
- **Free.** The same as continued without anything on the point.

What to use:

| The load is | Model it as |
|---|---|
| A pressure on the concrete face | the line load and `BarEnd.FREE` |
| Section forces `N`, `M`, with an unknown share in the bars | couple the edge to a point, load the point, and use `Continued` to it; the solver finds the shares |
| Section forces with a known share in the bars | the concrete share as a line load, the bar force on a point that the edge is not coupled to, and `Continued` to that point |

## Symmetry lines

At a symmetry line the edge is held at right angles to the line. For a bar that crosses at a right
angle, one anchored bar is all there is to it. For a skewed bar it depends on what the bar does at
the line:

```
bends at the line (V)          goes straight through (X)

   \   |   /                      \   |   /
    \  |  /                        \  |  /
     \ | /                          \ | /
      \|/                            \|/
       |                             /|\
       |                            / | \
                                   /  |  \

half model: one bar            half model: two bars, the bar and
                               the mirrored part of the other one
```

- **Bends.** One anchored bar. The other half pulls with the same y component, so `F * ey` is the
  real deviation force at the bend, and the concrete must carry it.
- **Goes straight through.** The whole structure is symmetric, so it has two crossing bars, and
  both leave a part in the half model. Give both parts, anchored at the same point. By symmetry they
  have the same stress; their y components cancel and `2 * F * ex` goes into the reaction. With only
  one of them the model gets a deviation force that does not exist.

fespec cannot tell the two apart, so nothing warns about a missing part.

## Kinematic couplings

- **Tip on the coupled edge.** Anchored and continued give the same result, for a skewed bar
  too. The edge moves as a rigid body with the point, so it makes no difference where on it the
  force acts. They differ when the bar goes to another point than the edge does.
- **Components.** The coupling must carry every translation the bar pulls in, else
  `coupling.continued`. A skewed bar needs both `ux` and `uy`.
- **Include `rz`** (in 3D the rotations the moments act on). Without it the edge can move but not
  turn. The moments are then taken by that restraint and do not show up as a reaction.
- **A rigid edge is a choice.** It stays straight and keeps its length, which also restrains the
  concrete next to it. Do not add a coupling only to have a place for the bar force.

## Limits of the free-end warning

`coupling.free_end` compares the axes of the held nodes with the direction of the bar.

- It looks at nodes, not edges. In a corner where two held edges meet, an element can have all its
  corners held; a tip inside it gives a false warning.
- It does not look at local-frame supports.
