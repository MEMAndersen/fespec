# 02 Architecture

[Index](../README.md) | Prev: [principles](01-principles.md) | Next: [mesh-link](10-mesh-link.md)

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
  domains:        list[Domain]            # label -> formulation + material + section
  overlays:       list[Overlay]           # additive data, e.g. smeared reinforcement
  frames:         dict[name, Frame]       # local bases for supports and loads
  supports:       list[Support]
  couplings:      list[Coupling]
  load_cases:     dict[name, LoadCase]
  combinations:   dict[name, Combination]
  analyses:       dict[name, Analysis]
  meta:           Meta                    # version, units note, description
```

Items reference each other by name (string keys), never by object identity. This keeps
JSON simple and lets validation report dangling names.

## Proposed modules

```
femspec/
  spec/         model.py selectors.py domains.py materials.py sections.py
                loads.py supports.py couplings.py analysis.py
  registry.py   # register_formulation, register_material, ...
  dofs.py       # DOF component vocabulary
  resolve/      resolve.py tables.py groups.py loads.py supports.py validation.py
  io/           json.py
  errors.py
```

## Data flow in `resolve()`

1. Read node table and element blocks from the mesh.
2. Resolve all selectors to row sets ([mesh-link](10-mesh-link.md)).
3. Resolve domains to element tables and per-element material/section indices.
4. Build DOF layout per node from the formulations active at that node.
5. Resolve supports, couplings and loads against that layout.
6. Run validation rules; raise `ValidationError(report)` if any error.
7. Return `ResolvedModel` ([resolved-model](21-resolved-model.md)).
