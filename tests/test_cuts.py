"""Sections that vary, bars in space, and cuts through beams and plates."""

import math
from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_allclose
from shapemesh import ElementType, Line, Mesh, MeshSettings, Rectangle, Vec3, build

from fespec import (
    Analysis,
    AnalysisKind,
    Bar,
    BeamBars,
    Bond,
    BondPartialFactors,
    Carrier,
    Concrete,
    Dof,
    Domain,
    EmbeddedBars,
    Formulation,
    Label,
    Load,
    LoadCase,
    ModelSpec,
    PartialFactorSet,
    Plate,
    PlateBars,
    RectangularBeam,
    Registries,
    ResolvedModel,
    Row,
    Section,
    Slots,
    Steel,
    Support,
    Taper,
    layers_at,
    resolve,
    section_at,
    strip_at,
    validate,
)
from fespec.integrate import load_vector

ATOL = 1e-9
BEAM = Formulation(
    name="test.beam",
    dim=1,
    element_types=frozenset({ElementType.LINE2}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.RZ)},
    material_kinds=frozenset({"concrete"}),
    section_kinds=frozenset({"rectangular_beam"}),
    overlay_kinds=frozenset({"beam_bars"}),
    tapers=True,
    bars_in_section=True,
    plane="xy",
)
PLATE = Formulation(
    name="test.plate",
    dim=2,
    element_types=frozenset({ElementType.TRI3}),
    dofs={Carrier.VERTEX: Slots(Dof.UZ)},
    material_kinds=frozenset({"concrete"}),
    section_kinds=frozenset({"plate"}),
    overlay_kinds=frozenset({"plate_bars"}),
    tapers=True,
    bars_in_section=True,
    plane="xy",
)
END = RectangularBeam(width=0.5, height=0.8, offset=-0.4)
MIDDLE = RectangularBeam(width=0.3, height=0.4, offset=-0.2)
HAUNCH = Taper((((0, 0), "end"), ((2, 0), "middle")))
WEDGE = Taper((((0, 0), "t400"), ((4, 0), "t200")))
BOTTOM = BeamBars(
    target="beam",
    material="B500",
    section="2d20",
    place=Row(face="bottom", distance=0.05, side=0.05),
)
BENT = EmbeddedBars(
    lines=[((0.1, -0.05), (2.5, -0.05), (2.8, -0.35), (5.0, -0.35))],
    hosts={"beam": "bond"},
    material="B500",
    section="2d20",
)
MESH_X = PlateBars(
    target="slab", material="B500", diameter=0.012, spacing=0.15, face="bottom", distance=0.035
)


def registries(*changes: Formulation) -> Registries:
    regs = Registries.with_builtins()
    names = {f.name for f in changes}
    for f in (*changes, *(f for f in (BEAM, PLATE) if f.name not in names)):
        regs.formulations.register(f)
    kinds = frozenset({BEAM.name, PLATE.name})
    regs.analyses.register(AnalysisKind(name="test.any", formulations=kinds))
    return regs


@pytest.fixture(scope="module")
def line() -> Mesh:
    return build([Line(Vec3(0, 0), Vec3(6, 0), label="beam")], MeshSettings(element_size=0.5))


@pytest.fixture(scope="module")
def square() -> Mesh:
    """A slab of 4 x 4 m, and its right half ``half``."""
    return build(
        [
            Rectangle(origin=Vec3(0, 0), dx=4.0, dy=4.0, label="slab"),
            Rectangle(origin=Vec3(2, 0), dx=2.0, dy=4.0, label="half"),
        ],
        MeshSettings(element_size=0.5),
    )


def beam(section: str | Taper = HAUNCH, **parts: BeamBars | EmbeddedBars) -> ModelSpec:
    return ModelSpec(
        materials={
            "C30": Concrete(fc=30.0, unit_weight=25.0),
            "B500": Steel(fy=500.0),
            "bond": Bond(fb=3.0),
        },
        sections={"end": END, "middle": MIDDLE, "2d20": Bar(diameter=0.02, count=2)},
        domains={
            "beam": Domain(target="beam", formulation=BEAM.name, material="C30", section=section)
        },
        overlays={k: v for k, v in parts.items() if isinstance(v, BeamBars)},
        couplings={k: v for k, v in parts.items() if isinstance(v, EmbeddedBars)},
        supports={"all": Support(target=Label("beam", 1), restrained=("rz",))},
    )


def slab(section: str | Taper = "t200", **parts: PlateBars | EmbeddedBars) -> ModelSpec:
    return ModelSpec(
        materials={"C30": Concrete(fc=30.0), "B500": Steel(fy=500.0), "bond": Bond(fb=3.0)},
        sections={"t200": Plate(t=0.2), "t400": Plate(t=0.4), "d16": Bar(diameter=0.016)},
        domains={
            "slab": Domain(target="slab", formulation=PLATE.name, material="C30", section=section)
        },
        overlays={k: v for k, v in parts.items() if isinstance(v, PlateBars)},
        couplings={k: v for k, v in parts.items() if isinstance(v, EmbeddedBars)},
        supports={"all": Support(target=Label("slab", 2), restrained=("uz",))},
    )


def in_slab(*lines: tuple[tuple[float, float, float], ...], w: float = 1.0) -> EmbeddedBars:
    return EmbeddedBars(
        lines=lines, hosts={"slab": None}, material="B500", section="d16", averaging_width=w
    )


def resolved(spec: ModelSpec, mesh: Mesh) -> ResolvedModel:
    return resolve(spec, mesh, registries=registries())


def codes(spec: ModelSpec, mesh: Mesh, *changes: Formulation) -> set[str]:
    return {i.code for i in validate(spec, mesh, registries=registries(*changes)).errors}


def test_section_of_a_tapered_beam(line: Mesh):
    model = resolved(beam(bottom=BOTTOM), line)
    for x, height, width in ((0.0, 0.8, 0.5), (1.25, 0.55, 0.375), (4.0, 0.4, 0.3)):
        cut = section_at(model, "beam", (x, 0.3))
        assert_allclose(cut.point, (x, 0, 0), atol=ATOL)
        (loop,) = cut.outline
        assert_allclose(np.ptp(loop, axis=0), (width, height), atol=ATOL)
        # The top is level, and the bars keep their distance to the bottom.
        assert_allclose(max(z for _, z in loop), 0.0, atol=ATOL)
        assert_allclose([b.z for b in cut.bars], 0.05 - height, atol=ATOL)
        assert_allclose([b.y for b in cut.bars], (0.05 - width / 2, width / 2 - 0.05), atol=ATOL)


def test_self_weight_follows_the_taper(line: Mesh):
    gravity = LoadCase(constant={"g": Load(target=Label("beam", 1), components={"gy": -1.0})})
    model = resolved(replace(beam(), load_cases={"g": gravity}), line)
    total = float(load_vector(model, model.loading("g").constant).sum())
    volume = 2.0 * (0.4 + 0.12 + 4 * 0.24) / 6 + 4 * 0.12
    # Linear between the nodes, so slightly more than the exact quadratic.
    assert_allclose(total, -25.0 * volume, rtol=3e-3)


def test_bent_bar_in_cuts(line: Mesh):
    model = resolved(beam("middle", bent=BENT), line)
    (bar,) = section_at(model, "beam", (1.0, 0.0)).bars
    assert_allclose((bar.y, bar.z, bar.inclination), (0.0, -0.05, 1.0), atol=ATOL)
    assert bar.count == 2
    assert_allclose(bar.area, 2 * math.pi * 1e-4, atol=ATOL)
    assert bar.distances == pytest.approx((0.9, 1.5 + 0.3 * math.sqrt(2) + 2.2))
    # fb u s / A = 4 fb s / d
    assert_allclose(bar.bond_stress, 4 * 3.0 * 0.9 / 0.02, rtol=ATOL)
    (sloping,) = section_at(model, "beam", (2.65, 0.0)).bars
    assert_allclose((sloping.z, sloping.inclination), (-0.2, math.sqrt(0.5)), atol=ATOL)
    (bend,) = section_at(model, "beam", (2.5, 0.0)).bars
    assert_allclose(bend.z, -0.05, atol=ATOL)
    (tip,) = section_at(model, "beam", (0.1, 0.0)).bars
    assert tip.bond_stress == 0.0
    assert section_at(model, "beam", (0.05, 0.0)).bars == ()
    assert section_at(model, "beam", (5.5, 0.0)).bars == ()


def test_anchored_ends_need_no_length(line: Mesh):
    model = resolved(beam("middle", bent=replace(BENT, start="anchored")), line)
    (bar,) = section_at(model, "beam", (0.5, 0.0)).bars
    assert_allclose(bar.bond_stress, 600 * (2.0 + 0.3 * math.sqrt(2) + 2.2), rtol=ATOL)
    both = replace(BENT, start="anchored", end="anchored")
    (bar,) = section_at(resolved(beam("middle", bent=both), line), "beam", (0.5, 0.0)).bars
    assert bar.bond_stress == math.inf


def test_design_values_reach_the_bars(line: Mesh):
    spec = replace(
        beam("middle", bent=BENT),
        factors={"uls": PartialFactorSet(kinds=(BondPartialFactors(fb=1.5),))},
        load_cases={"g": LoadCase()},
        analyses={"uls": Analysis(kind="test.any", loading="g", factors="uls")},
    )
    model = resolved(spec, line)
    (plain,) = section_at(model, "beam", (1.0, 0.0)).bars
    (design,) = section_at(model.for_analysis("uls"), "beam", (1.0, 0.0)).bars
    assert_allclose(design.bond_stress, plain.bond_stress / 1.5, rtol=ATOL)


def test_strip_of_a_plate_shows_the_bars_across_it(square: Mesh):
    across = replace(MESH_X, angle=90.0, distance=0.047)
    single = in_slab(((0.0, 2.1, 0.05), (4.0, 2.1, 0.05)))
    model = resolved(slab(x=MESH_X, y=across, single=single), square)
    cut = strip_at(model, "slab", (1.0, 2.0), width=1.0)
    assert_allclose(cut.outline, [[(-0.5, -0.1), (0.5, -0.1), (0.5, 0.1), (-0.5, 0.1)]], atol=ATOL)
    mesh = [b for b in cut.bars if b.source == "x"]
    assert_allclose([b.y for b in mesh], 0.15 * np.arange(-3, 4), atol=ATOL)
    assert_allclose([b.z for b in mesh], -0.065, atol=ATOL)
    (bar,) = [b for b in cut.bars if b.source == "single"]
    assert_allclose((bar.y, bar.z), (0.1, 0.05), atol=ATOL)
    assert {b.source for b in cut.bars} == {"x", "single"}
    turned = strip_at(model, "slab", (1.0, 2.0), width=1.0, angle=90.0)
    assert {b.source for b in turned.bars} == {"y"}
    # At the edge the strip is as wide as the plate that there is.
    edge = strip_at(model, "slab", (1.0, 3.9), width=1.0)
    assert_allclose(max(y for y, _ in edge.outline[0]), 0.1, atol=ATOL)
    assert max(b.y for b in edge.bars) <= 0.1


def test_layers_of_a_plate(square: Mesh):
    extra = replace(MESH_X, target="half", face="top", angle=90.0)
    model = resolved(slab(WEDGE, x=MESH_X, extra=extra), square)
    (left,) = layers_at(model, "slab", (1.0, 1.1))
    assert_allclose((left.height, left.area), (0.035 - 0.175, MESH_X.area), atol=ATOL)
    _, right = layers_at(model, "slab", (3.0, 1.1))
    assert_allclose((right.height, right.angle), (0.125 - 0.035, 90.0), atol=ATOL)


@pytest.mark.parametrize("x", [(2.0, 2.0), (2.0, 1.93), (2.0, 0.0), (2.0, 0.3)])
def test_many_bars_give_the_area_of_a_layer(square: Mesh, x: tuple[float, float]):
    """Also at an edge, where a part of the averaging width is outside of the plate."""
    ys = 0.05 + 0.1 * np.arange(40)
    bars = in_slab(*(((0.0, float(y), -0.06), (4.0, float(y), -0.06)) for y in ys))
    layers = layers_at(resolved(slab(bars=bars), square), "slab", x)
    assert_allclose(sum(b.area for b in layers), math.pi * 0.008**2 / 0.1, rtol=0.01)
    assert_allclose([b.height for b in layers], -0.06, atol=ATOL)


def test_weight_of_one_bar_in_a_plate(square: Mesh):
    bar = in_slab(((1.0, 2.0, -0.05), (2.0, 2.0, -0.05), (2.1, 2.0, 0.05), (3.0, 2.0, 0.05)), w=0.8)
    model = resolved(slab(bar=bar), square)
    area = math.pi * 0.008**2
    (near,) = layers_at(model, "slab", (1.5, 2.2))
    assert_allclose(near.area, area * (1 - 0.2 / 0.8) / 0.8, rtol=ATOL)
    (sloping,) = layers_at(model, "slab", (2.05, 2.0))
    assert_allclose((sloping.height, sloping.inclination), (0.0, math.sqrt(0.5)), atol=ATOL)
    # One layer at a bend, none past the ends or out of reach.
    assert len(layers_at(model, "slab", (2.0, 2.0))) == 1
    assert len(layers_at(model, "slab", (3.0, 2.0))) == 1
    assert layers_at(model, "slab", (3.1, 2.0)) == ()
    assert layers_at(model, "slab", (1.5, 2.9)) == ()


@pytest.mark.parametrize(
    ("line_", "point"),
    [
        (((0.1, -0.05), (5.0, -0.45)), "(2.8"),
        (((0.1, 0.05), (5.0, -0.05)), "(0.1, 0.05"),
        (((0.1, -0.05), (6.5, -0.05)), "(6.5"),
    ],
)
def test_bars_that_leave_the_beam(line: Mesh, line_: tuple[tuple[float, float], ...], point: str):
    report = validate(
        beam("middle", bent=replace(BENT, lines=[line_])), line, registries=registries()
    )
    (issue,) = report.errors
    assert issue.code == "coupling.outside"
    assert point in issue.message or "line 0" in issue.message


def test_errors(line: Mesh, square: Mesh):
    bent = beam("middle", bent=BENT)
    assert codes(beam(), line, replace(BEAM, tapers=False)) == {"section.taper"}
    assert codes(bent, line, replace(BEAM, bars_in_section=False)) == {"coupling.host_dim"}
    odd: dict[str, Section] = {**beam().sections, "middle": Plate(t=0.2)}
    assert codes(replace(beam(), sections=odd), line) == {"section.taper"}
    missing = Taper((((0, 0), "end"), ((2, 0), "nothing")))
    assert codes(beam(missing), line) == {"ref.dangling"}
    wide = replace(BENT, averaging_width=1.0)
    assert codes(beam("middle", bent=wide), line) == {"coupling.averaging_width"}
    bar = in_slab(((0.0, 2.0, 0.0), (4.0, 2.0, 0.0)))
    assert codes(slab(bar=bar), square) == set()
    assert codes(slab(bar=replace(bar, averaging_width=None)), square) == {
        "coupling.averaging_width"
    }
    for z, y in ((0.11, 2.0), (0.0, 4.1)):
        out = in_slab(((0.0, y, z), (4.0, y, z)))
        assert codes(slab(bar=out), square) == {"coupling.outside"}
    # The row does not fit in the thin end of the taper.
    deep = replace(BOTTOM, place=Row(face="top", distance=0.5, side=0.05))
    assert codes(beam(bottom=deep), line) == {"overlay.position"}
    assert codes(slab(WEDGE, x=replace(MESH_X, distance=0.3)), square) == {"overlay.position"}


def test_warning_for_bars_that_are_far_apart(square: Mesh):
    bars = in_slab(*(((0.0, y, 0.0), (4.0, y, 0.0)) for y in (0.5, 1.0, 1.5)), w=1.0)
    report = validate(slab(bars=bars), square, registries=registries())
    assert [i.code for i in report.warnings] == ["coupling.averaging_width"]
    report = validate(
        slab(bars=replace(bars, averaging_width=2.0)), square, registries=registries()
    )
    assert not report.warnings


def test_cuts_need_the_right_domain(line: Mesh, square: Mesh):
    with pytest.raises(TypeError, match="not a beam"):
        section_at(resolved(slab(), square), "slab", (1.0, 1.0))
    with pytest.raises(TypeError, match="not a plate"):
        layers_at(resolved(beam("middle"), line), "beam", (1.0, 0.0))
