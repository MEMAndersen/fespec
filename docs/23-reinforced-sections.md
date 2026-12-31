# 23 Reinforced sections (planned)

[Index](../README.md) | Prev: [serialization](22-serialization.md) | Next: [reference-cases](30-reference-cases.md)

Implemented so far: `PlateBars` ([domains](15-domains.md#overlays-additive)). The rest is the plan for giving a model its reinforced sections, so that a
solver can calculate strengths that are typed in by hand today, such as the yield moments of a plate.
fespec describes the section and where its bars are. The solver calculates.

Status per part: **agreed** (Mads, 2026-12-31) or **proposed**. Names are suggestions.

## Shapes (proposed)

```python
"t": TBeam(width=1.2, height=0.6, web=0.3, flange=0.15),
"poly": PolygonBeam(points=((-0.3, 0), (0.3, 0), (0.2, 0.5), (-0.2, 0.5))),
```

- `PolygonBeam` takes its corners as `(y, z)` and may have `holes`. Its origin is on the beam line. The
  other kinds keep the beam line at the middle of the height and the width, moved by `offset`.
- Common shapes get a kind of their own, so that they are given by dimensions.
- `BeamSection.parts` (rectangles) cannot describe a polygon. A section gives an `outline` with holes
  instead, and a consumer cuts that into layers or cells. `area` and `contains` follow from it. No mesh
  and no new dependency.

## Tapers (agreed)

A section stays plain numbers. The domain goes from one named section to another between points:

```python
sections={
    "mid": RectangularBeam(width=0.3, height=0.4, offset=-0.2),
    "end": RectangularBeam(width=0.5, height=0.8, offset=-0.4),
},
domains={"haunch": Domain(..., section=Taper(((0, 0), "end"), ((2, 0), "mid")))},
```

- Every dimension varies linearly between two points, `offset` too (here the top stays flat). It is
  constant across the line between them, and constant outside the first and last point.
- The sections of a taper are of one kind. Two polygons have the same number of corners, and each corner
  moves in a straight line to its partner.
- It works for `RectangularBeam`, `IBeam`, `TBeam`, `PolygonBeam`, `Plate` and `Thickness`. A sudden step
  is two domains. A thickness that varies in two directions, such as a cone, needs another rule later.
- Self weight follows the taper.
- Coordinates are allowed here, because the geometry is the data ([principles](01-principles.md), 2).
- Rejected: a varying number inside a section, `height=Linear(...)`. It ties the section to one place in
  the model, and width and height can end up with different paths.

## Bars placed in a section (agreed: overlays; proposed: the rules)

Rows of bars stay overlays, so they can stop along a beam or change across a slab. `BeamBars` gets a
`place` instead of `z`, `y` and `spread` (it is not released yet, so this breaks nothing):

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

- The number of bars is the `count` of the `Bar` section. `At` needs as many points.
- A `Row` whose height crosses a gap, as in a U or a box, is an error. Use `Between`.
- A bar outside the outline is an error (`overlay.position`), also anywhere along a taper.

`PlateBars(target, material, diameter, spacing, face, distance, angle)` is one layer of evenly spaced
bars in a plate, with the exact area per width (done).

## Bars in space (agreed for beams, proposed for plates)

The general way is [`EmbeddedBars`](18-couplings.md#embedded-bars): bars as points in global
coordinates, with bond and ends. It takes hosts of dim 2 and 3 in discs and solids today. It gets
**beams and plates** as hosts, for example for bent-up bars:

```python
"bent_up": EmbeddedBars(
    lines=[((0.05, 0.25), (1.0, 0.25), (1.5, -0.25), (5.0, -0.25))],
    hosts={"beam": "C30_bond"}, material="B500", section="2d20", start="anchored",
)
```

- **Beam.** The plane across the beam at any station cuts the bars. Resolve gives, for each crossing, the
  position `(y, z)` in the section, the direction of the bar, and the distance along the bar to each end.
- **Plate.** At any point, resolve gives the bars nearby with the distance across the bar, the height,
  the direction, and the distances to the ends. How far to look is the averaging width below.
- A bar counts only in the domains in `hosts`. A beam below a slab does not get the bars of the slab.
- A part of a bar outside the outline of a beam or the thickness of a plate is an error
  (`coupling.outside`).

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

- `w` is an option of the plate domain, 1 m by default. The model has no units, so the default has to be
  given by the user or follow from the thickness (open, [Q19](41-open-questions.md)). It never depends on
  the mesh.
- At edges and openings the weight is divided by its integral over the plate that exists across the bar,
  so the total area of steel is right.
- Warn when the spacing is more than about `w / 3`.
- The bars are averaged, not the strength. Each keeps its own height and direction, and the strength is
  calculated once from all of them.
- A narrow band is smeared out: twice the bars in a 1 m band give 8.5 instead of 10 bars per metre in the
  middle of it with `w` = 1 m. Use a smaller `w` where that matters.

## Stress-strain curves (proposed)

`Concrete` and `Steel` get an optional `curve`, for section analysis:

- a named curve, such as `ParabolaRectangle()`, that takes its strengths from the material, or
- `Points(((strain, stress), ...))`, piecewise linear, with tension positive.

A curve carries its strain limits in compression and tension. The end of a concrete curve in tension is
not a failure of the section, so the two limits are separate. Consumers that need no curve ignore it.

## Reading a section

`section_at(model, domain, point)` returns the section that a cut gives: the outline, the materials, and
the bars with positions, areas and directions. It is plain data, and can also be built directly, without
a model or a mesh. It is the input of a section tool.

## Order

1. `PlateBars` (done); `BeamBars.place` with `Row` and `At`; `section_at`.
2. `Taper`.
3. `outline`, `TBeam`, `PolygonBeam`; `Around` and `Between`.
4. `EmbeddedBars` in beams, then in plates with the averaging width.
5. `curve` on materials, together with the first section tool that reads it.

Each new kind or field needs an entry in the [format history](format-history.md) and a new golden file.
