# 18 Couplings

[Index](../README.md) | Prev: [boundary-conditions](17-boundary-conditions.md) | Next: [analysis](19-analysis.md)

Couplings link parts of the model that are not plain shared-node continuity.

| kind | Data | Example |
|---|---|---|
| `embedded` | `domain` (1D/2D), `host` domain(s) | ReCoDeAn discrete bars in a disc |
| `rigid_to_point` | `target` (curve or surface), `reference` point label, `frame?` | ReCoDeAn curve-to-point connection, load introduction |
| `tie` | `source`, `target`, components | shell-to-solid, mesh tying (later) |
| `interface` | `target` line/surface, material | joints, sliding planes (later) |

## Embedded

- With shapemesh, a bar labelled inside a surface is fragmented into the surface, so bar nodes
  are mesh nodes and the bar shares nodes with the host. Then "embedded" is plain node sharing.
- If bars are meshed separately (non-conforming), resolve computes host element row and local
  coordinates per bar node, as ReCoDeAn `TriEmbeddedBar` does.
- Spec says which; default conforming. Non-conforming is a later milestone.

## Reference point

A `rigid_to_point` coupling adds the reference node's DOFs (layout from its frame and the
components requested). Loads and supports can then target the reference point label.

## Material on a coupling

Couplings that carry force (connection capacity, interface) name a material like domains do.
