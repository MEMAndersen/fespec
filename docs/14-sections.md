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
| `beam` | `area, Iy, Iz, J, orientation` | beams (later) |

- `Bar(diameter=0.020, count=3)` is three round bars, e.g. side by side through the thickness of
  a disc. Another shape gives `area` and `perimeter` per bar instead of `diameter`. `total_area`
  and `total_perimeter` are for all bars. The perimeter is only needed for bond.
- Registered types with `kind` discriminator, like materials.
- `orientation` (local axis reference vector) lives on the section or domain, never on the
  mesh.
- Layered sections (shell layers, smeared reinforcement as layers) list
  `(material, thickness or ratio, angle, z)` entries. Decide in
  [open-questions](41-open-questions.md) whether smeared reinforcement is a section layer or a
  domain overlay.
