# 21 Resolved model

[Index](../README.md) | Prev: [validation](20-validation.md) | Next: [serialization](22-serialization.md)

Output of `resolve(spec, mesh, analysis=None)`. Read only. All indices are zero-based rows.

```
ResolvedModel
  spec, mesh                      # kept for reference, not mutated
  nodes: (n, 3) float, node_tags: (n,)
  dof_layout: DofLayout           # offsets, components, dof(node, comp)
  domains: tuple[ResolvedDomain]
  overlays: tuple[ResolvedOverlay]
  supports: ResolvedSupports      # dof indices restrained, prescribed (idx, value)
  couplings: tuple[ResolvedCoupling]
  load_cases: dict[name, ResolvedLoadCase]
  frames: dict[name, (3, 3) array]

ResolvedDomain
  name, formulation: Formulation, material, section, options
  blocks: dict[ElementType, ElementTable]   # connectivity in node rows, element tags
  entity_rows: per element, source shapemesh entity tag

ResolvedLoadCase
  scaled, constant: tuple[ResolvedLoad]
ResolvedLoad
  rows: element or node rows, element_type, values at element nodes (nel, nnode, ncomp),
  components: tuple[str], frame
```

## Notes

- Element tables per domain per element type, so a consumer loops
  `for dom in model.domains: kernel = my_kernels[dom.formulation.name]`.
- Material and section stay as spec objects (small). Per-element arrays only where values vary.
- A consumer can build its own global DOF numbering from `dof_layout`; the default one is
  provided for convenience.
- plato's `Model` becomes a special case: one domain, TRI3, components `uz rx ry`.
