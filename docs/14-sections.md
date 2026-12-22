# 14 Sections

[Index](../README.md) | Prev: [materials](13-materials.md) | Next: [domains](15-domains.md)

A section describes the cross-section data that turns a lower-dim element into a structural
member. Solids need none.

| kind | Fields | For |
|---|---|---|
| `thickness` | `t` | discs |
| `plate` | `t`, optional `offset` | plates (often with yield moments material, `t` optional) |
| `shell` | `t`, `offset`, optional `layers` | shells |
| `bar` | `area`, optional `perimeter` | trusses, embedded bars |
| `beam` | `area, Iy, Iz, J, orientation` | beams (later) |

- `Bar.perimeter` is the surface that bond acts on, per unit length. When omitted, the section
  counts as one round bar (`2 sqrt(pi area)`), which is on the safe side for several bars.
  `Bar.round(diameter, count)` gives the area and perimeter of `count` round bars, e.g. the bars
  side by side through the thickness of a disc.
- Registered types with `kind` discriminator, like materials.
- `orientation` (local axis reference vector) lives on the section or domain, never on the
  mesh.
- Layered sections (shell layers, smeared reinforcement as layers) list
  `(material, thickness or ratio, angle, z)` entries. Decide in
  [open-questions](41-open-questions.md) whether smeared reinforcement is a section layer or a
  domain overlay.
