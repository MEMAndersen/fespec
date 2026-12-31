"""Reinforcement bars in plates (docs/15-domains.md)."""

import math
from dataclasses import replace

import pytest
from numpy.testing import assert_allclose
from shapemesh import ElementType, Mesh, MeshSettings, Rectangle, Vec3, build

from fespec import (
    Carrier,
    Concrete,
    Dof,
    Domain,
    Formulation,
    Label,
    ModelSpec,
    Plate,
    PlateBars,
    PlateYieldMoments,
    Registries,
    Section,
    Slots,
    SpecError,
    Steel,
    Support,
    resolve,
    validate,
)

RTOL = 1e-12
PLATE = Formulation(
    name="test.plate.tri3",
    dim=2,
    element_types=frozenset({ElementType.TRI3}),
    dofs={Carrier.VERTEX: Slots(Dof.UZ)},
    material_kinds=frozenset({"concrete", "plate_yield_moments"}),
    section_kinds=frozenset({"plate"}),
    section_optional_for=frozenset({"plate_yield_moments"}),
    overlay_kinds=frozenset({"plate_bars"}),
    plane="xy",
)
BARS = PlateBars(
    target="slab", material="B500", diameter=0.012, spacing=0.15, face="bottom", distance=0.035
)


@pytest.fixture
def plate_regs() -> Registries:
    regs = Registries.with_builtins()
    regs.formulations.register(PLATE)
    return regs


@pytest.fixture(scope="module")
def slab() -> Mesh:
    shape = Rectangle(origin=Vec3(0, 0), dx=1.0, dy=1.0, label="slab")
    return build([shape], MeshSettings(element_size=1.0))


def _spec(
    *,
    material: str = "C30",
    section: str | None = "s",
    plate: Section | None = None,
    **bars: PlateBars,
) -> ModelSpec:
    return ModelSpec(
        materials={
            "C30": Concrete(fc=30.0),
            "moments": PlateYieldMoments(mpx=1.0, mpxn=1.0, mpy=1.0, mpyn=1.0),
            "B500": Steel(fy=500.0),
        },
        sections={"s": plate or Plate(t=0.2)},
        domains={
            "slab": Domain(
                target="slab", formulation=PLATE.name, material=material, section=section
            )
        },
        overlays=dict(bars),
        supports={"all": Support(target=Label("slab", 2), restrained=("uz",))},
    )


def test_area_and_height():
    assert_allclose(BARS.area, math.pi * 0.006**2 / 0.15, rtol=RTOL)
    assert_allclose(BARS.height(0.2), -0.065, rtol=RTOL)
    assert_allclose(replace(BARS, face="top").height(0.2), 0.065, rtol=RTOL)


@pytest.mark.parametrize(
    "changes",
    [
        {"diameter": 0.0},
        {"spacing": -0.1},
        {"distance": 0.0},
        {"diameter": 0.2},
        {"face": "left"},
        {"face": ["top"]},
        {"angle": math.inf},
    ],
)
def test_bad_values_are_refused(changes: dict[str, object]):
    with pytest.raises(SpecError, match=r"PlateBars\."):
        replace(BARS, **changes)


def test_bars_resolve_to_their_plate(slab: Mesh, plate_regs: Registries):
    model = resolve(_spec(bottom=BARS), slab, registries=plate_regs)
    (bars,) = model.overlays
    assert bars.overlay == BARS
    assert bars.material == Steel(fy=500.0)
    assert set(bars.blocks) == {"slab"}


@pytest.mark.parametrize("plate", [Plate(t=0.03), Plate()])
def test_bars_need_a_thickness_around_them(slab: Mesh, plate_regs: Registries, plate: Plate):
    report = validate(_spec(plate=plate, bottom=BARS), slab, registries=plate_regs)
    (issue,) = report.errors
    assert (issue.code, issue.ref) == ("overlay.position", ("overlays", "bottom", "distance"))


def test_unknown_steel_is_an_error(plate_regs: Registries):
    report = validate(_spec(bottom=replace(BARS, material="B600")), registries=plate_regs)
    (issue,) = report.errors
    assert (issue.code, issue.ref) == ("ref.dangling", ("overlays", "bottom", "material"))


def test_only_some_materials_may_go_without_a_section(plate_regs: Registries):
    assert not validate(_spec(material="moments", section=None), registries=plate_regs).errors
    (issue,) = validate(_spec(section=None), registries=plate_regs).errors
    assert issue.code == "section.missing"


def test_section_optional_for_must_be_accepted_materials():
    with pytest.raises(SpecError, match="section_optional_for"):
        replace(PLATE, section_optional_for=frozenset({"steel"}))
