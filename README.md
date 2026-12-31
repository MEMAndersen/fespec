# fespec

A general, plain-data **model specification** for finite element models, built on
[shapemesh](https://pypi.org/project/shapemesh/). The spec says *what* the model is
(materials, sections, formulations, loads, supports, analysis) and links to the mesh only
through shapemesh labels. A resolver turns spec + mesh into validated numpy tables that an
FE code (FELA, FESA, ...) consumes.

Status: alpha. The spec, JSON codec, domains, DOF layout, supports, loads, kinematic
couplings and embedded bars are implemented. Versions below 1.0 may change the API between minor releases; see
the [changelog](https://github.com/MEMAndersen/fespec/blob/main/CHANGELOG.md).

## Install

```
pip install fespec
```

Requires Python 3.13 or newer. Gmsh comes in through shapemesh.

## Pipeline

```
shapemesh shapes --build()--> Mesh
                               |
ModelSpec (plain data) --------+--> resolve() --> ResolvedModel --> solver (consumer package)
                                       |
                                  ValidationReport
```

## Example

A 5 x 5 plate meshed with shapemesh, simply supported on two edges and loaded by a
uniform pressure. The formulation is registered here only to keep the example
self-contained; a solver package normally registers its own.

```python
import fespec
from fespec import (
    Carrier,
    Dof,
    Domain,
    Formulation,
    Label,
    Load,
    LoadCase,
    LoadComp,
    ModelSpec,
    Per,
    PlateYieldMoments,
    Slots,
    Support,
)
from shapemesh import ElementType, Line, MeshSettings, Rectangle, build

# 1. Geometry and mesh with shapemesh; labels are how the spec refers to the mesh.
mesh = build(
    [
        Rectangle(origin=(0, 0), dx=5, dy=5, label="slab"),
        Line((0, 0), (5, 0), label="south"),
        Line((0, 5), (5, 5), label="north"),
    ],
    MeshSettings(element_size=1.0),
)

# 2. The FE code declares its element once (here a plate triangle with w, rx, ry).
fespec.formulations.register(
    Formulation(
        name="example.plate",
        dim=2,
        element_types=frozenset({ElementType.TRI3}),
        dofs={Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY)},
        material_kinds=frozenset({"plate_yield_moments"}),
        plane="xy",
    )
)

# 3. The model as plain data: no mesh objects, JSON-serializable.
spec = ModelSpec(
    materials={"rc": PlateYieldMoments(mpx=10.0, mpxn=10.0, mpy=10.0, mpyn=10.0)},
    domains={"slab": Domain(target="slab", formulation="example.plate", material="rc")},
    supports={"edges": Support(target=Label("south", 1) | Label("north", 1), restrained=(Dof.UZ,))},
    load_cases={
        "live": LoadCase(
            scaled={"q": Load(target="slab", per=Per.AREA, components={LoadComp.FZ: -2.0})}
        )
    },
)

# 4. Validate and resolve: numpy tables for the solver, or every issue at once.
model = fespec.resolve(spec, mesh)
print(model.dof_layout.size, "DOFs,", len(model.supports.restrained), "restrained")
```

## Design documents

The design lives in [`docs/`](https://github.com/MEMAndersen/fespec/tree/main/docs) in the
repository (it is not part of the package). Read in order. Each file is short and covers one
concept.

| # | File | Topic |
|---|------|-------|
| 00 | [scope](https://github.com/MEMAndersen/fespec/blob/main/docs/00-scope.md) | What is in and out |
| 01 | [principles](https://github.com/MEMAndersen/fespec/blob/main/docs/01-principles.md) | Design rules |
| 02 | [architecture](https://github.com/MEMAndersen/fespec/blob/main/docs/02-architecture.md) | Layers, modules, data flow |
| 03 | [authoring](https://github.com/MEMAndersen/fespec/blob/main/docs/03-authoring.md) | Writing specs: levels, defaults, enums |
| 04 | [tooling](https://github.com/MEMAndersen/fespec/blob/main/docs/04-tooling.md) | uv, ruff, pyright, pytest, CI |
| 05 | [bar ends](https://github.com/MEMAndersen/fespec/blob/main/docs/05-bar-ends.md) | Modelling notes: free, anchored and continued bars, skewed bars, symmetry lines |
| 10 | [mesh-link](https://github.com/MEMAndersen/fespec/blob/main/docs/10-mesh-link.md) | Labels, selectors |
| 11 | [dofs](https://github.com/MEMAndersen/fespec/blob/main/docs/11-dofs.md) | Kinematic components, carriers |
| 12 | [formulations](https://github.com/MEMAndersen/fespec/blob/main/docs/12-formulations.md) | Element/formulation registry |
| 13 | [materials](https://github.com/MEMAndersen/fespec/blob/main/docs/13-materials.md) | Material models |
| 14 | [sections](https://github.com/MEMAndersen/fespec/blob/main/docs/14-sections.md) | Thickness, plate/shell/bar sections |
| 15 | [domains](https://github.com/MEMAndersen/fespec/blob/main/docs/15-domains.md) | Assigning formulation + material + section to regions |
| 16 | [loads](https://github.com/MEMAndersen/fespec/blob/main/docs/16-loads.md) | Loads and load cases |
| 17 | [boundary-conditions](https://github.com/MEMAndersen/fespec/blob/main/docs/17-boundary-conditions.md) | Supports, prescribed DOFs |
| 18 | [couplings](https://github.com/MEMAndersen/fespec/blob/main/docs/18-couplings.md) | Kinematic coupling, embedded bars, ties |
| 19 | [analysis](https://github.com/MEMAndersen/fespec/blob/main/docs/19-analysis.md) | Analysis and solver settings |
| 20 | [validation](https://github.com/MEMAndersen/fespec/blob/main/docs/20-validation.md) | Rules and error reporting |
| 21 | [resolved-model](https://github.com/MEMAndersen/fespec/blob/main/docs/21-resolved-model.md) | Output of `resolve()` |
| 22 | [serialization](https://github.com/MEMAndersen/fespec/blob/main/docs/22-serialization.md) | JSON, versioning |
| 23 | [reinforced-sections](https://github.com/MEMAndersen/fespec/blob/main/docs/23-reinforced-sections.md) | Planned: shapes, tapers, bars in beams and plates, curves |
| - | [format history](https://github.com/MEMAndersen/fespec/blob/main/docs/format-history.md) | JSON format versions |
| 30 | [reference-cases](https://github.com/MEMAndersen/fespec/blob/main/docs/30-reference-cases.md) | Models the design must express |
| 40 | [roadmap](https://github.com/MEMAndersen/fespec/blob/main/docs/40-roadmap.md) | Milestones |
| 41 | [open-questions](https://github.com/MEMAndersen/fespec/blob/main/docs/41-open-questions.md) | Undecided items |
| - | [implementation plan](https://github.com/MEMAndersen/fespec/blob/main/docs/impl/README.md) | Stages, pause points, [naming](https://github.com/MEMAndersen/fespec/blob/main/docs/impl/naming.md), [decisions](https://github.com/MEMAndersen/fespec/blob/main/docs/impl/decisions.md) |

[CLAUDE.md](https://github.com/MEMAndersen/fespec/blob/main/CLAUDE.md) holds conventions for AI-assisted implementation.
