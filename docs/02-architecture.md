# 02 Architecture

[Index](../README.md) | Prev: [principles](01-principles.md) | Next: [authoring](03-authoring.md)

## Layers

| Layer | Owns | Depends on |
|---|---|---|
| 1. Spec | `ModelSpec` and its items. Plain data. | nothing (stdlib) |
| 2. Registry | Formulation, material, section, load-distribution types | Spec |
| 3. Resolve | `resolve()`, validation, `ResolvedModel` | Spec, Registry, shapemesh, numpy |
| 4. Consumer | Element kernels, assembly, solver | Resolved model |

## ModelSpec

```
ModelSpec
  materials:      dict[name, Material]
  sections:       dict[name, Section]
  domains:        dict[name, Domain]          # label -> formulation + material + section
  overlays:       dict[name, Overlay]          # additive data, e.g. smeared reinforcement
  couplings:      dict[name, Coupling]    # kinematic, embedded_bars
  frames:         dict[name, Frame]       # local bases for supports and loads
  supports:       dict[name, Support]
  load_cases:     dict[name, LoadCase]
  combinations:   dict[name, Combination]
  factors:        dict[name, PartialFactorSet]   # partial factors on strengths, per analysis
  analyses:       dict[name, Analysis]
  description:    str
```

The format version lives in the JSON document, not on the spec (S3).
Edit helpers (D6): `spec.with_(field=...)`, `spec.with_item(collection, name, item)`,
`spec.without_item(collection, name)`.

Every collection is keyed by a stable name (D3), including supports and loads. Items reference
each other by name (string keys), never by object identity. This keeps JSON simple, lets
validation report dangling names, and lets a GUI offer valid names in a drop down. The name is the dict key only; items carry no
`name` field, so it cannot disagree with the key.

## Proposed modules

```
fespec/
  spec/         model.py selectors.py names.py domains.py materials.py sections.py
                frames.py loads.py supports.py analysis.py
  registry.py   # Registry[T], Formulation, AnalysisKind
  registries.py # Registries, default instances, built-in item types
  targets.py    # plain-string shorthand -> selectors
  validate.py   # validate(spec, registries=None)
  kinematics.py # Dof, LoadComp, CONJUGATE, Carrier
  validation/   issues.py
  resolve/      model.py mesh_index.py selection.py domains.py dofs.py frames.py
                supports.py paths.py loads.py
  validation/   issues.py collector.py spec_rules.py
  integrate.py  # optional reference integrator (Q6)
  io/           codec.py
  errors.py
```

## Data flow in `resolve()`

1. Read node table and element blocks from the mesh.
2. Resolve all selectors to row sets ([mesh-link](10-mesh-link.md)).
3. Resolve domains to element tables and per-element material/section indices.
4. Resolve couplings; kinematic coupling points add their components, embedded bars are split
   by host element.
5. Build DOF layout per node from the formulations active at that node and the reference
   nodes.
6. Resolve supports and loads against that layout.
7. Run validation rules; raise `ValidationError(report)` if any error.
8. Return `ResolvedModel` ([resolved-model](21-resolved-model.md)).
