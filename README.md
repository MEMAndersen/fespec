# fespec

A general, plain-data **model specification** for finite element models, built on
[shapemesh](https://pypi.org/project/shapemesh/). The spec says *what* the model is
(materials, sections, formulations, loads, supports, analysis) and links to the mesh only
through shapemesh labels. A resolver turns spec + mesh into validated numpy tables that an
FE code (FELA, FESA, ...) consumes.

Status: planning. Tooling is set up (see [tooling](docs/04-tooling.md)); no library code yet.

## Pipeline

```
shapemesh shapes --build()--> Mesh
                               |
ModelSpec (plain data) --------+--> resolve() --> ResolvedModel --> solver (plato, ReCoDeAn, ...)
                                       |
                                  ValidationReport
```

## Plan files

Read in order. Each file is short and covers one concept.

| # | File | Topic |
|---|------|-------|
| 00 | [scope](docs/00-scope.md) | What is in and out |
| 01 | [principles](docs/01-principles.md) | Design rules |
| 02 | [architecture](docs/02-architecture.md) | Layers, modules, data flow |
| 03 | [authoring](docs/03-authoring.md) | Writing specs: levels, defaults, enums |
| 04 | [tooling](docs/04-tooling.md) | uv, ruff, pyright, pytest, CI |
| 10 | [mesh-link](docs/10-mesh-link.md) | Labels, selectors |
| 11 | [dofs](docs/11-dofs.md) | Kinematic components, carriers |
| 12 | [formulations](docs/12-formulations.md) | Element/formulation registry |
| 13 | [materials](docs/13-materials.md) | Material models |
| 14 | [sections](docs/14-sections.md) | Thickness, plate/shell/bar sections |
| 15 | [domains](docs/15-domains.md) | Assigning formulation + material + section to regions |
| 16 | [loads](docs/16-loads.md) | Loads and load cases |
| 17 | [boundary-conditions](docs/17-boundary-conditions.md) | Supports, prescribed DOFs |
| 18 | [couplings](docs/18-couplings.md) | Embedded elements, ties, reference nodes |
| 19 | [analysis](docs/19-analysis.md) | Analysis and solver settings |
| 20 | [validation](docs/20-validation.md) | Rules and error reporting |
| 21 | [resolved-model](docs/21-resolved-model.md) | Output of `resolve()` |
| 22 | [serialization](docs/22-serialization.md) | JSON, versioning |
| - | [format history](docs/format-history.md) | JSON format versions |
| 30 | [reference-cases](docs/30-reference-cases.md) | Models the design must express |
| 40 | [roadmap](docs/40-roadmap.md) | Milestones |
| 41 | [open-questions](docs/41-open-questions.md) | Undecided items |
| - | [implementation plan](docs/impl/README.md) | Stages, pause points, [naming](docs/impl/naming.md), [decisions](docs/impl/decisions.md) |

[CLAUDE.md](CLAUDE.md) holds conventions for AI-assisted implementation.
