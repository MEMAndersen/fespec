# 21 Resolved model

[Index](../README.md) | Prev: [validation](20-validation.md) | Next: [serialization](22-serialization.md)

Output of `resolve(spec, mesh, *, analysis=None, registries=None)`. Read only. All indices are zero-based
rows. Spec-level errors stop before the mesh stage; then every mesh issue is collected and one
`ValidationError` is raised. Warnings stay on `model.report`.

```
ResolvedModel
  spec, mesh                      # kept for reference, not mutated
  index: MeshIndex                # mesh-wide tables per element type, group lookups
  report: ValidationReport        # warnings
  nodes: (n, 3) float, node_tags: (n,)
  topology: Topology              # edges (n, 2), faces (n, 3), n_cells, per-type entity rows
  dof_layout: DofLayout           # per carrier: components, counts, table; dof(carrier, row, comp, slot)
  domains: tuple[ResolvedDomain]
  overlays: tuple[ResolvedOverlay]
  couplings: tuple[ResolvedKinematicCoupling]   # fespec kinds only
  supports: ResolvedSupports      # dof indices restrained, prescribed (idx, value)
  load_cases: dict[name, ResolvedLoadCase]
  combinations: dict[name, ResolvedLoadCase]   # loads carry term factors
  frames: dict[name, ResolvedFrame]
  analysis: str | None            # the analysis resolved for
  materials: dict[name, Material] # design materials (f_k / gamma) if the analysis has factors
  loading(name=None) -> ResolvedLoadCase
  elements() -> (domain, element_type, ElementTable) for every table
  select(selector) -> dict[ElementType, ElementTable]   # any selector, its dim; for results, cuts

ResolvedDomain
  name, formulation: Formulation, material, section, options   # material as in model.materials
  blocks: dict[ElementType, ElementTable]
  count                # elements over all types

ElementTable           # stores only source + rows; the rest is gathered on first use, cached
  source: TypeTable    # shared mesh-wide table of this type (index.tables[t]), never copied
  rows (m,)            # rows into source
  element_type, count
  connectivity (m, k)  # node rows
  tags (m,)            # element tags, reporting only
  entity_tags (m,)     # source shapemesh entity per element
  coordinates (m, k, 3)
  subset(mask) -> ElementTable

Topology
  edges (n_edges, 2)       # ascending vertex rows = canonical direction
  faces (n_faces, 3)       # ascending vertex rows (tet faces)
  elements[ElementType]    # ElementEntities: edges, edge_flips, faces, face_flips, cells,
                           # indexed by mesh-wide row (ElementTable.rows), -1 outside domains
  edge_axes(nodes), face_axes(nodes), lookup(carrier, vertices), entities_in(carrier, rows)

DofLayout
  carriers[Carrier]: CarrierLayout(components, counts (n,), table (n, max_count, n_comp))
  size; dof(carrier, row, comp, slot=0); dofs(carrier, rows, comp) -> (m, max_count)

ResolvedOverlay
  name, overlay, material
  blocks: dict[host domain name, dict[ElementType, ElementTable]]

ResolvedLoadCase
  name, scaled, constant: tuple[ResolvedLoad]
ResolvedLoad
  name, case, factor, per, frame
  elements: ElementTable    # shares the mesh table; element_type, rows, connectivity
  values (m, k, ncomp) at element nodes, read only, components: tuple[str]
```

## Notes

- Element tables per domain per element type, so a consumer loops
  `for dom in model.domains: kernel = my_kernels[dom.formulation.name]`.
- Mesh data is stored once, in `index.tables`. Domain and overlay tables hold `rows` and a
  reference to it, so many overlays on one domain cost one int array each. A pickled model
  writes each shared table once.
- Material and section stay as spec objects (small). Per-element arrays only where values vary.
- A consumer can build its own global DOF numbering from `dof_layout`; the default one is
  provided for convenience.
- plato's `Model` becomes a special case: one domain, TRI3, components `uz rx ry`.
