# 21 Resolved model

[Index](../README.md) | Prev: [validation](20-validation.md) | Next: [serialization](22-serialization.md)

Output of `resolve(spec, mesh, *, registries=None)`. Read only. All indices are zero-based
rows. Spec-level errors stop before the mesh stage; then every mesh issue is collected and one
`ValidationError` is raised. Warnings stay on `model.report` and are logged
([validation](20-validation.md)).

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
  couplings: tuple[ResolvedKinematicCoupling | ResolvedEmbeddedBars | ResolvedSectionBars]
  kinematic_couplings, embedded_bars, section_bars   # the couplings of one kind
  supports: ResolvedSupports      # dof indices restrained, prescribed (idx, value)
  load_cases: dict[name, ResolvedLoadCase]
  combinations: dict[name, ResolvedLoadCase]   # loads carry term factors
  frames: dict[name, ResolvedFrame]
  analysis: str | None            # None, or the analysis of a for_analysis view
  materials: dict[name, Material] # characteristic; design (f_k / gamma) in a view
  for_analysis(name) -> ResolvedModel   # view sharing every array, design materials
  loading(name=None) -> ResolvedLoadCase
  elements() -> (domain, element_type, ElementTable) for every table
  select(selector) -> dict[ElementType, ElementTable]   # any selector, its dim; for results, cuts

ResolvedDomain
  name, formulation: Formulation, material, material_name, section, options   # material as in model.materials
  blocks: dict[ElementType, ElementTable]
  count                # elements over all types
  taper                # None, or the Taper; section is then that of its first station
  section_at(point)    # the section at a point, for any domain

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
  name, overlay, material, material_name   # material as in model.materials
  section                                  # if the overlay names one, e.g. BeamBars
  blocks: dict[host domain name, dict[ElementType, ElementTable]]

ResolvedEmbeddedBars    # see 18-couplings.md
  name, coupling, material, section            # material and bonds as in model.materials
  bonds: dict[host domain name, Bond | None], bond_strengths (s,)
  offsets (n_bars + 1,), bars (s,)             # segments of each bar, bar of each segment
  points (s, 2, 3), lengths (s,), stations (s, 2), pieces (s,)
  blocks: dict[host domain name, dict[ElementType, BarHosts(segments, elements, xi, primary)]]

ResolvedSectionBars     # bars in beams and plates, see 23-reinforced-sections.md
  name, coupling, material, section, bonds
  lines: tuple[(n, 3) float], stations: tuple[(n,) float]   # points and distances along each bar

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
- A plate-only model is a special case: one domain, TRI3, components `uz rx ry`.

## Repr

A default dataclass repr prints every array in full, so a model of a few dozen elements fills
the screen. The resolved objects print short instead (`fespec._repr`):

- `ResolvedModel` prints a summary of counts and names; print a field to see more of it.

  ```
  ResolvedModel(nodes=198, elements={TRI6: 86}, domains={'beam': 86},
    overlays=('h_bars', 'v_bars'), couplings=('joint',), dofs=397, restrained=12,
    prescribed=0, frames=(), load_cases=('LC1', 'LC2'), combinations=('ULS',), warnings=0)
  ```

- Every other resolved dataclass (`TypeTable`, `Topology`, `ElementEntities`, `DofLayout`,
  `CarrierLayout`, `ResolvedLoadCase`, `ResolvedLoad`, `ResolvedFrame`, `ResolvedSupports`,
  `Projection`, `ResolvedKinematicCoupling`, `ResolvedEmbeddedBars`, `BarHosts`,
  `ResolvedOverlay`, `LinePath`, `ConstraintRows`,
  `NodalLoads`) prints its fields with each array as dtype and shape, e.g. `int64[86, 3]`,
  mappings as plain dicts, string enums as their value and other enums by name.
- `ElementTable` prints as `ElementTable(TRI6, count=86)`, without its shared mesh table.
- `ResolvedDomain` names its formulation and gives each element table as a count.
- `MeshIndex` prints node count, element count per type and number of groups.

`model.nodes` and `model.node_tags` are plain numpy arrays and print as numpy does.
