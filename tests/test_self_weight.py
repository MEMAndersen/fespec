"""Self weight: its size in each kind of domain, and what it refuses (docs/16-loads.md)."""

import numpy as np
import pytest
from numpy.testing import assert_allclose
from shapemesh import Box, ElementType, Line, Mesh, MeshSettings, Rectangle, Vec3, build

from fespec import (
    Bar,
    Carrier,
    Concrete,
    Dof,
    Domain,
    Formulation,
    IBeam,
    Label,
    LinearAlongPath,
    Load,
    LoadCase,
    LoadComp,
    ModelSpec,
    Per,
    Plate,
    RectangularBeam,
    Registries,
    ResolvedModel,
    Section,
    Slots,
    SpecError,
    Thickness,
    resolve,
    validate,
)
from fespec.integrate import nodal_loads

from .conftest import DISC

RTOL = 1e-12
GAMMA = 25.0
DOWN = {"gy": -1.0}

SOLID = Formulation(
    name="test.solid.tet4",
    dim=3,
    element_types=frozenset({ElementType.TET4}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ)},
    material_kinds=frozenset({"concrete"}),
)
BEAM = Formulation(
    name="test.beam",
    dim=1,
    element_types=frozenset({ElementType.LINE3}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY), Carrier.EDGE: Slots(Dof.UX, Dof.UY)},
    material_kinds=frozenset({"concrete"}),
    section_kinds=frozenset({"rectangular_beam"}),
)


@pytest.fixture(scope="module")
def mesh() -> Mesh:
    """Two walls side by side, and an area over both."""
    return build(
        shapes=[
            Rectangle(origin=Vec3(0, 0), dx=2.0, dy=1.0, label="west"),
            Rectangle(origin=Vec3(2, 0), dx=1.0, dy=1.0, label="east"),
            Rectangle(origin=Vec3(0, 0), dx=3.0, dy=1.0, label="both"),
        ],
        settings=MeshSettings(0.5, order=2),
    )


@pytest.fixture
def spec(regs: Registries) -> ModelSpec:
    regs.formulations.register(BEAM)
    disc = DISC.name
    return ModelSpec(
        materials={"heavy": Concrete(fc=30.0, unit_weight=GAMMA), "none": Concrete(fc=30.0)},
        sections={"thin": Thickness(t=0.2), "thick": Thickness(t=0.5)},
        domains={
            "west": Domain(target="west", formulation=disc, material="heavy", section="thin"),
            "east": Domain(target="east", formulation=disc, material="heavy", section="thick"),
        },
    )


def loaded(spec: ModelSpec, target: Label, components: dict[str, float]) -> ModelSpec:
    load = Load(target=target, components=components)
    return spec.with_(load_cases={"LC": LoadCase(constant={"weight": load})})


def total(model: ResolvedModel, comp: str) -> float:
    vector = nodal_loads(model).constant
    layout = model.dof_layout
    found = 0.0
    for carrier, count in (
        (Carrier.VERTEX, len(model.nodes)),
        (Carrier.EDGE, len(model.topology.edges)),
    ):
        dofs = layout.dofs(carrier, np.arange(count), comp).ravel()
        found += float(vector[dofs[dofs >= 0]].sum())
    return found


def test_each_domain_has_its_own_weight(spec: ModelSpec, mesh: Mesh, regs: Registries):
    model = resolve(loaded(spec, Label("both", 2), {"gx": 0.1, "gy": -1.0}), mesh, registries=regs)
    west, east = model.loading("LC").constant
    assert west.components == east.components == (LoadComp.FX, LoadComp.FY)
    assert west.per is Per.AREA
    assert_allclose(west.values[..., 1], -GAMMA * 0.2, rtol=RTOL)
    assert_allclose(east.values[..., 1], -GAMMA * 0.5, rtol=RTOL)
    weight = GAMMA * (0.2 * 2.0 + 0.5 * 1.0)
    assert_allclose(total(model, "uy"), -weight, rtol=RTOL)
    assert_allclose(total(model, "ux"), 0.1 * weight, rtol=RTOL)


def test_a_part_of_a_domain(spec: ModelSpec, mesh: Mesh, regs: Registries):
    whole = spec.with_(
        domains={
            "all": Domain(target="both", formulation=DISC.name, material="heavy", section="thin")
        }
    )
    model = resolve(loaded(whole, Label("east", 2), DOWN), mesh, registries=regs)
    assert_allclose(total(model, "uy"), -GAMMA * 0.2, rtol=RTOL)


def test_a_beam_weighs_its_area(spec: ModelSpec, regs: Registries):
    line = Line(start=Vec3(0, 1), end=Vec3(2, 1), label="girder")
    mesh = build(shapes=[line], settings=MeshSettings(0.5, order=2))
    beam = Domain(target="girder", formulation=BEAM.name, material="heavy", section="b300")
    changed = spec.with_item("sections", "b300", RectangularBeam(width=0.3, height=0.5))
    changed = changed.with_(domains={"girder": beam})
    model = resolve(loaded(changed, Label("girder", 1), DOWN), mesh, registries=regs)
    (load,) = model.loading("LC").constant
    assert load.per is Per.LENGTH
    assert_allclose(total(model, "uy"), -GAMMA * 0.3 * 0.5 * 2.0, rtol=RTOL)


def test_a_solid_needs_no_section(spec: ModelSpec, regs: Registries):
    regs.formulations.register(SOLID)
    box = build(
        shapes=[Box(origin=Vec3(0, 0, 0), dx=1.0, dy=2.0, dz=3.0, label="box")],
        settings=MeshSettings(1.0),
    )
    solid = spec.with_(
        domains={"box": Domain(target="box", formulation=SOLID.name, material="heavy")}
    )
    model = resolve(loaded(solid, Label("box", 3), {"gz": -1.0}), box, registries=regs)
    (load,) = model.loading("LC").constant
    assert load.per is Per.VOLUME
    assert load.components == (LoadComp.FZ,)
    assert load.elements.count == model.domains[0].count
    assert_allclose(load.values, -GAMMA, rtol=RTOL)


@pytest.mark.parametrize(
    ("section", "volume"),
    [
        (Plate(t=0.25), 0.25),
        (Plate(), None),
        (Bar(area=3e-4, count=2), 6e-4),
        (IBeam(width=0.2, height=0.2, web=0.01, flange=0.02), 2 * 0.2 * 0.02 + 0.16 * 0.01),
    ],
)
def test_volume_of_a_section(section: Section, volume: float | None):
    assert section.volume == (None if volume is None else pytest.approx(volume))


def codes(spec: ModelSpec, mesh: Mesh, regs: Registries) -> list[str]:
    return [issue.code for issue in validate(spec, mesh, registries=regs).errors]


def test_what_is_missing_is_reported_once(spec: ModelSpec, mesh: Mesh, regs: Registries):
    both = loaded(spec, Label("both", 2), DOWN)
    assert codes(both, mesh, regs) == []
    west = spec.domains["west"]
    light = both.with_item(
        "domains",
        "west",
        Domain(target="west", formulation=DISC.name, material="none", section="thin"),
    )
    assert codes(light, mesh, regs) == ["weight.material"]
    assert codes(both.with_(domains={"west": west}), mesh, regs) == [
        "domain.gap",
        "weight.domain",
    ]
    assert codes(loaded(spec, Label("both", 2), {"gz": -1.0}), mesh, regs) == ["component.unknown"]


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"components": {"gy": -1.0, "fy": 1.0}}, "load of its own"),
        ({"frame": "skew"}, "global axes"),
        ({"target": Label("corner", 0)}, "no self weight"),
        (
            {
                "target": Label("girder", 1),
                "distribution": LinearAlongPath(path_start=(0, 0), end={"gy": 0.0}),
            },
            "distribution",
        ),
    ],
)
def test_what_a_load_refuses(change: dict[str, object], match: str):
    fields: dict[str, object] = {"target": Label("west", 2), "components": DOWN}
    with pytest.raises(SpecError, match=match):
        Load(**{**fields, **change})  # pyright: ignore[reportArgumentType]


def test_unit_weight_is_positive():
    with pytest.raises(SpecError, match="unit_weight"):
        Concrete(fc=30.0, unit_weight=0.0)
