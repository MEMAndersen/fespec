# 14 Sections

[Index](../README.md) | Prev: [materials](13-materials.md) | Next: [domains](15-domains.md)

A section describes the cross-section data that turns a lower-dim element into a structural
member. Solids need none.

| kind | Fields | For |
|---|---|---|
| `thickness` | `t` | discs |
| `plate` | `t`, optional `offset` | plates (often with yield moments material, `t` optional) |
| `shell` | `t`, `offset`, optional `layers` | shells |
| `bar` | `diameter`, or `area` and optional `perimeter`; `count=1` | trusses, embedded bars |
| `rectangular_beam` | `width`, `height`, optional `up`, `offset` | beams |
| `i_beam` | `width`, `height`, `web`, `flange`, optional `up`, `offset` | beams |

- `Bar(diameter=0.020, count=3)` is three round bars, e.g. side by side through the thickness of
  a disc. Another shape gives `area` and `perimeter` per bar instead of `diameter`. `total_area`
  and `total_perimeter` are for all bars. The perimeter is only needed for bond.
- `Section.volume` is the volume per area or per length, for self weight. A consumer kind overrides it.
- Registered types with `kind` discriminator, like materials.
- The direction of the local axes (`BeamSection.up`) lives on the section, never on the mesh.
- Layered sections (shell layers, smeared reinforcement as layers) list
  `(material, thickness or ratio, angle, z)` entries. Decide in
  [open-questions](41-open-questions.md) whether smeared reinforcement is a section layer or a
  domain overlay.

## Beams

```python
sections={
    "b300": RectangularBeam(width=0.300, height=0.500),
    "heb200": IBeam(width=0.200, height=0.200, web=0.009, flange=0.015),
    "3d20": Bar(diameter=0.020, count=3),
},
overlays={
    "bottom": BeamBars(target="beam", material="B500", section="3d20", z=-0.19, spread=0.20),
},
```

- A `BeamSection` gives its shape as rectangles (`parts`), not as `area, Iy, Iz`. A consumer can then
  integrate stresses over it, and derive the constants it needs. The fillets of an `IBeam` are left
  out. For another shape, subclass `BeamSection` and register the kind.
- **Local axes**, from `fespec.beams.beam_axes`: `x` along the beam, `z` along the height, and `y`
  along the width with `y = z x x`. `z` points to `up`, less its part along the beam.
- Without `up`, `z` points to global `z`, and for a beam along that axis to global `x`. For a
  formulation with `plane="xy"` the height lies in the plane instead: `z` points to global `y`, and for
  a beam along that axis to global `x`. The top of a section never depends on the order of the nodes in
  the mesh, so give `up` only when the default is not what you want. An `up` along a beam is an error
  (`section.up`).
- The beam line lies at the middle of the section. `offset` moves the section along `z`, e.g. half the
  height for a beam below a slab. Loads and supports still act on the line.
- `BeamBars` is one row of bars along the beam. `z` and `y` are measured from the middle of the section,
  not from the beam line. The `count` of its `Bar` section is the number of bars, evenly spaced over
  `spread`. Bars outside the section are an error (`overlay.position`). It is an overlay, as
  `SmearedReinforcement` is, so the bars can stop along a beam that is drawn as several lines.
