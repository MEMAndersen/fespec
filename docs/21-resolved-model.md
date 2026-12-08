# 21 Resolved model

[Index](../README.md) | Prev: [validation](20-validation.md) | Next: [serialization](22-serialization.md)

Output of `resolve(spec, mesh, *, registries=None)`. Read only. All indices are zero-based
rows. Spec-level errors stop before the mesh stage; then every mesh issue is collected and one
`ValidationError` is raised. Warnings stay on `model.report`.

```
ResolvedModel
  spec, mesh                      # kept for reference, not mutated
  index: MeshIndex                # mesh-wide tables per element type, group lookups
  report: ValidationReport        # warnings
  nodes: (n, 3) float, node_tags: (n,)
  dof_layout: DofLayout           # offsets, components, dof(node, comp)
  domains: tuple[ResolvedDomain]
  overlays: tuple[ResolvedOverlay]
  supports: ResolvedSupports      # dof indices restrained, prescribed (idx, value)
  couplings: tuple[ResolvedCoupling]
  load_cases: dict[name, ResolvedLoadCase]
  frames: dict[name, (3, 3) array]
  elements() -> (domain, element_type, ElementTable) for every table

ResolvedDomain
  name, formulation: Formulation, material, section, options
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

ResolvedOverlay
  name, overlay, material
  blocks: dict[host domain name, dict[ElementType, ElementTable]]

ResolvedLoadCase
  scaled, constant: tuple[ResolvedLoad]
ResolvedLoad
  rows: element or node rows, element_type, values at element nodes (nel, nnode, ncomp),
  components: tuple[str], frame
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
