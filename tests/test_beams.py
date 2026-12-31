"""Beam sections, bars in beams and the local axes of beams (docs/14-sections.md)."""

import math
from collections.abc import Callable

import numpy as np
import pytest
from numpy.testing import assert_allclose
from shapemesh import ElementType, Line, Mesh, MeshSettings, Vec3, build

from fespec import (
    At,
    Bar,
    BeamBars,
    Between,
    Carrier,
    Concrete,
    Dof,
    Domain,
    Formulation,
    IBeam,
    Label,
    ModelSpec,
    Placement,
    RectangularBeam,
    Registries,
    Row,
    Section,
    Slots,
    SpecError,
    Steel,
    Support,
    resolve,
    validate,
)
from fespec.beams import beam_axes

ATOL = 1e-12
BEAM = Formulation(
    name="test.beam.line2",
    dim=1,
    element_types=frozenset({ElementType.LINE2}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.RZ)},
    material_kinds=frozenset({"concrete", "steel"}),
    section_kinds=frozenset({"rectangular_beam", "i_beam"}),
    overlay_kinds=frozenset({"beam_bars"}),
    plane="xy",
)
RECTANGLE = RectangularBeam(width=0.3, height=0.5)


@pytest.fixture
def beam_regs() -> Registries:
    regs = Registries.with_builtins()
    regs.formulations.register(BEAM)
    return regs


@pytest.fixture(scope="module")
def corner() -> Mesh:
    """A column from (0, 0) to (0, 3) and a beam from there to (4, 3), one element each."""
    lines = [
        Line(Vec3(0, 0), Vec3(0, 3), label="column"),
        Line(Vec3(0, 3), Vec3(4, 3), label="beam"),
    ]
    return build(lines, MeshSettings(element_size=10.0))


def _spec(section: Section = RECTANGLE, **bars: BeamBars) -> ModelSpec:
    return ModelSpec(
        materials={"C30": Concrete(fc=30.0), "B500": Steel(fy=500.0)},
        sections={"s": section, "3d20": Bar(diameter=0.02, count=3)},
        domains={
            name: Domain(target=name, formulation=BEAM.name, material="C30", section="s")
            for name in ("column", "beam")
        },
        overlays=dict(bars),
        supports={"foot": Support(target=Label("column", 1), restrained=("ux", "uy", "rz"))},
    )


def _row(**changes: object) -> BeamBars:
    place = Row(face="bottom", distance=0.05, side=0.05)
    values = {"target": "beam", "material": "B500", "section": "3d20", "place": place}
    return BeamBars(**(values | changes))  # pyright: ignore[reportArgumentType]


def _line(*ends: tuple[float, float, float]) -> np.ndarray:
    return np.array([ends])


def test_parts_of_the_sections():
    assert RECTANGLE.parts == ((0.3, 0.5, 0.0, 0.0),)
    assert_allclose(RECTANGLE.area, 0.15, atol=ATOL)
    heb = IBeam(width=0.2, height=0.2, web=0.009, flange=0.015)
    assert_allclose(heb.area, 2 * 0.2 * 0.015 + 0.17 * 0.009, atol=ATOL)
    # The parts fill the height.
    assert_allclose(sum(p.height for p in heb.parts), 0.2, atol=ATOL)
    bottom, web, top = heb.parts
    assert_allclose((bottom.z, web.z, top.z), (-0.0925, 0.0, 0.0925), atol=ATOL)


def test_contains():
    heb = IBeam(width=0.2, height=0.2, web=0.009, flange=0.015)
    assert heb.contains(0.1, 0.1)
    assert heb.contains(0.0, 0.0)
    assert not heb.contains(0.05, 0.0)
    assert not heb.contains(0.0, 0.11)


@pytest.mark.parametrize(
    "make",
    [
        lambda: RectangularBeam(width=0.0, height=0.5),
        lambda: RectangularBeam(width=0.3, height=0.5, up=(0.0, 0.0, 0.0)),
        lambda: RectangularBeam(width=0.3, height=0.5, offset=math.inf),
        lambda: IBeam(width=0.2, height=0.2, web=0.3, flange=0.015),
        lambda: IBeam(width=0.2, height=0.2, web=0.009, flange=0.1),
        lambda: _row(place=(0.0, -0.2)),
        lambda: _row(section=""),
    ],
)
def test_bad_values_are_rejected(make: Callable[[], object]):
    with pytest.raises(SpecError):
        make()


@pytest.mark.parametrize("plane", ["xy", "any"])
def test_axes_do_not_depend_on_the_order_of_the_nodes(plane: str):
    a, b = (0.0, 0.0, 0.0), (3.0, 1.0, 0.0)
    kind = "xy" if plane == "xy" else "any"
    forward = beam_axes(_line(a, b), RECTANGLE, plane=kind)[0]
    backward = beam_axes(_line(b, a), RECTANGLE, plane=kind)[0]
    assert_allclose(forward[2], backward[2], atol=ATOL)
    for axes in (forward, backward):
        assert_allclose(axes @ axes.T, np.eye(3), atol=ATOL)
        assert_allclose(np.linalg.det(axes), 1.0, atol=ATOL)


def test_default_axes():
    along_x = _line((0, 0, 0), (2, 0, 0))
    along_y = _line((0, 0, 0), (0, 2, 0))
    along_z = _line((0, 0, 0), (0, 0, 2))
    assert_allclose(beam_axes(along_x, RECTANGLE, plane="xy")[0, 2], (0, 1, 0), atol=ATOL)
    assert_allclose(beam_axes(along_y, RECTANGLE, plane="xy")[0, 2], (1, 0, 0), atol=ATOL)
    assert_allclose(beam_axes(along_x, RECTANGLE)[0, 2], (0, 0, 1), atol=ATOL)
    assert_allclose(beam_axes(along_y, RECTANGLE)[0, 2], (0, 0, 1), atol=ATOL)
    assert_allclose(beam_axes(along_z, RECTANGLE)[0, 2], (1, 0, 0), atol=ATOL)


def test_up_loses_its_part_along_the_beam():
    section = RectangularBeam(width=0.3, height=0.5, up=(5.0, 0.0, 2.0))
    axes = beam_axes(_line((0, 0, 0), (2, 0, 0)), section)[0]
    assert_allclose(axes[2], (0, 0, 1), atol=ATOL)


def test_resolved_bars_carry_their_section(corner: Mesh, beam_regs: Registries):
    spec = _spec(bottom=_row(), column=_row(target="column"))
    model = resolve(spec, corner, registries=beam_regs)
    bottom, column = model.overlays
    assert bottom.section == spec.sections["3d20"]
    assert bottom.material == spec.materials["B500"]
    assert set(bottom.blocks) == {"beam"}
    assert set(column.blocks) == {"column"}


def test_up_along_a_beam_is_an_error(corner: Mesh, beam_regs: Registries):
    section = RectangularBeam(width=0.3, height=0.5, up=(0.0, 1.0, 0.0))
    report = validate(_spec(section), corner, registries=beam_regs)
    (issue,) = report.errors
    assert (issue.code, issue.ref) == ("section.up", ("domains", "column", "section"))
    with pytest.raises(ValueError, match="runs along a beam"):
        beam_axes(_line((0, 0, 0), (0, 2, 0)), section)


@pytest.mark.parametrize(
    "place",
    [
        At(points=((0.0, 0.0), (0.0, 0.1), (0.0, -0.26))),
        Row(face="top", distance=0.6, side=0.05),
        Row(face="top", distance=0.05, side=0.16),
        Between(start=(-0.2, 0.0), end=(0.1, 0.0)),
    ],
)
def test_bars_outside_the_section_are_an_error(
    corner: Mesh, beam_regs: Registries, place: Placement
):
    report = validate(_spec(bottom=_row(place=place)), corner, registries=beam_regs)
    (issue,) = report.errors
    assert (issue.code, issue.ref) == ("overlay.position", ("overlays", "bottom", "place"))


@pytest.mark.parametrize(("section", "code"), [("missing", "ref.dangling"), ("s", "section.kind")])
def test_bars_need_a_bar_section(beam_regs: Registries, section: str, code: str):
    report = validate(_spec(bottom=_row(section=section)), registries=beam_regs)
    (issue,) = report.errors
    assert (issue.code, issue.ref) == (code, ("overlays", "bottom", "section"))
