# 23 Reinforced sections

[Index](../README.md) | Prev: [serialization](22-serialization.md) | Next: [reference-cases](30-reference-cases.md)

A model gives its reinforced sections, so that a solver can calculate strengths that would otherwise be
typed in by hand, such as the yield moments of a plate. fespec describes the section and where its bars
are. The solver calculates.

## Shapes

```python
"t": TBeam(width=1.2, height=0.6, web=0.3, flange=0.15),
"poly": PolygonBeam(points=((-0.3, 0), (0.3, 0), (0.2, 0.5), (-0.2, 0.5))),
```

- `PolygonBeam` takes its corners as `(y, z)` and may have `holes`. Its origin is on the beam line. The
  other kinds keep the beam line at the middle of the height and the width, moved by `offset`.
- Common shapes get a kind of their own, so that they are given by dimensions.
- `BeamSection.outline` gives any shape as closed loops: the outer ones counterclockwise, the holes
  clockwise. `area` and `contains` follow from it. `parts` gives the shape as rectangles, and is empty for
  a shape that is not made of them. A consumer cuts the outline into layers or cells.

## Tapers

A section stays plain numbers. The domain goes from one named section to another between points:

```python
sections={
    "mid": RectangularBeam(width=0.3, height=0.4, offset=-0.2),
    "end": RectangularBeam(width=0.5, height=0.8, offset=-0.4),
},
domains={"haunch": Domain(..., section=Taper((((0, 0), "end"), ((2, 0), "mid"))))},
```

- Every dimension varies linearly between two points, `offset` too (here the top stays flat). It is
  constant across the line between them, and constant outside the first and last point.
- The sections of a taper are of one kind. Two polygons have the same number of corners, and each corner
  moves in a straight line to its partner. Anything else is an error (`section.taper`).
- It works for every beam section, `Plate` and `Thickness`. A sudden step is two domains. A thickness that
  varies in two directions, such as a cone, needs another rule later.
- `ResolvedDomain.section_at(point)` gives the section at a point, and `ResolvedDomain.section` that of
  the first station. A formulation has to declare `tapers=True`, so a consumer that only reads `section`
  never sees a taper.
- Self weight follows the taper, linearly between the nodes of an element.
- Coordinates are allowed here, because the geometry is the data ([principles](01-principles.md), 2).
- Rejected: a varying number inside a section, `height=Linear(...)`. It ties the section to one place in
  the model, and width and height can end up with different paths.

## Bars placed in a section

Rows of bars are overlays, so they can stop along a beam or change across a slab. `BeamBars` says where
they are with a `place`:

```python
"bottom": BeamBars(target="beam", material="B500", section="4d20",
                   place=Row(face="bottom", distance=0.05, side=0.05)),
```

| Rule | Places the bars | In a taper |
|---|---|---|
| `Row(face, distance, side)` | in a row at a distance from the top or bottom, over the width there less `side` at each end | follow the shape |
| `Around(distance)` | along the outline, one in each outward corner and the rest evenly | follow the shape |
| `Between(start, end)` | evenly on a line between two `(y, z)` points | stay |
| `At(points)` | at given `(y, z)` points | stay |

- The number of bars is the `count` of the `Bar` section. `At` needs as many points, and `Around` at least
  one for each outward corner.
- Distances run to the middle of the bars. Points are measured from the middle of the section, or from the
  origin of a `PolygonBeam`.
- A `Row` whose height crosses a gap, as in a U or a box, is an error. Use `Between`.
- A bar outside the outline is an error (`overlay.position`), also anywhere along a taper.

`PlateBars(target, material, diameter, spacing, face, distance, angle)` is one layer of evenly spaced
bars in a plate, with the exact area per width.

## Bars in space

The general way is [`EmbeddedBars`](18-couplings.md#embedded-bars): bars as points in global
coordinates, with bond and ends. Beams and plates can be their hosts, for example for bent-up bars:

```python
"bent_up": EmbeddedBars(
    lines=[((0.05, 0.25), (1.0, 0.25), (1.5, -0.25), (5.0, -0.25))],
    hosts={"beam": "C30_bond"}, material="B500", section="2d20", start="anchored",
)
```

- A group has hosts of one sort: discs and solids, whose bars are split into segments
  (`model.embedded_bars`), or beams and plates, whose bars are cut (`model.section_bars`).
- The formulation of a beam or plate has to declare `bars_in_section=True`.
- **Beam.** The plane across the beam at any station cuts the bars. Each crossing has its position in the
  section, the direction of the bar, and the distances along the bar to its ends.
- **Plate.** Each point has layers from the bars nearby, with their height, direction and area per width.
- A bar counts only in the domains in `hosts`. A beam below a slab does not get the bars of the slab.
- A part of a bar outside the outline of a beam or the thickness of a plate is an error
  (`coupling.outside`). It is checked at a few points of each piece of a bar.
- Bond: a bar can carry `bond_stress = fb * perimeter * distance / area` at a distance from its nearest
  free end. It has no limit when both ends are anchored, or when the host has no bond. A consumer takes
  the lower of this and the yield stress.
- A bar across a beam or plate at a slant acts along the member with its `inclination`, the cosine of the
  angle. The rest of its force is a shear force, which is not part of the cut.

### Averaging width of a plate

The strength of a plate is per width, so a single bar has to be spread. A 1 m strip that counts bars
jumps when a bar enters or leaves it. The average over strips that are moved sideways does not. In the
limit of small steps a bar at the distance `d` counts with the weight

```
g(d) = max(0, 1 - |d| / w) / w        area per width: sum of A g(d)
```

| Spacing, `w` = 1 m | One strip, error in area | Averaged strips |
|---|---|---|
| 150 mm | -10 % to +5 % | -0.3 % to +0.5 % |
| 300 mm | -10 % to +20 % | -1 % to +2 % |

- `w` is `EmbeddedBars.averaging_width`. It is required when a host is a plate, because the model has no
  units and so no natural default. It never depends on the mesh.
- At edges and openings the weight is divided by its integral over the plate that exists across the bar,
  so the total area of steel is right.
- A spacing above `w / 3` gives the warning `coupling.averaging_width`.
- The bars are averaged, not the strength. Each keeps its own height and direction, and the strength is
  calculated once from all of them.
- A narrow band is smeared out: twice the bars in a 1 m band give 8.5 instead of 10 bars per metre in the
  middle of it with `w` = 1 m. Use a smaller `w` where that matters.

## Stress-strain curves

`Concrete` and `Steel` take an optional `curve`, for section analysis:

- `ParabolaRectangle(peak=0.002, ultimate=0.0035, exponent=2)` takes its strength from the material.
- `StressStrain(points, compression, tension=None)` is piecewise linear, with tension positive.

A curve carries its strain limits in compression and tension. The end of a concrete curve in tension is
not a failure of the section, so the two limits are separate, and `tension=None` means no limit. Partial
factors scale the stresses of a `StressStrain` like the strengths. Consumers that need no curve ignore it.

## Reading a section

| Function | Returns |
|---|---|
| `section_at(model, domain, point)` | `SectionCut`: outline, material, and the bars of a beam as `CutBar`, from overlays and bars in space |
| `strip_at(model, domain, point, width=, angle=0)` | the same for a strip of a plate, with every bar at its place, for a drawing |
| `layers_at(model, domain, point)` | the bars of a plate per width as `PlateLayer`, for its strength |
| `beam_cut(model, domain, table, element, t)` | the cut of one beam element, without looking it up |

The point is projected on the domain. Positions `(y, z)` in a cut are from the beam line or the middle
plane of the plate, along the local axes. A cut is plain data, and can also be built directly, without a
model or a mesh.
