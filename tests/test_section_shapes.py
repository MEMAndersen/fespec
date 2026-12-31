"""Outlines of sections, rules for placing bars, and sections between two others."""

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from numpy.testing import assert_allclose

from fespec import (
    Around,
    At,
    BeamSection,
    Between,
    Concrete,
    ConcretePartialFactors,
    IBeam,
    ParabolaRectangle,
    PolygonBeam,
    RectangularBeam,
    Row,
    SpecError,
    Steel,
    SteelPartialFactors,
    StressStrain,
    Taper,
    TBeam,
)
from fespec.spec.sections import blend, same_shape

ATOL = 1e-12
RECTANGLE = RectangularBeam(width=0.3, height=0.5)
TEE = TBeam(width=1.2, height=0.6, web=0.3, flange=0.15)
HEB = IBeam(width=0.2, height=0.2, web=0.009, flange=0.015)
BOX = PolygonBeam(
    points=((-0.3, 0.0), (0.3, 0.0), (0.5, 0.8), (-0.5, 0.8)),
    holes=(((-0.2, 0.2), (0.2, 0.2), (0.3, 0.6), (-0.3, 0.6)),),
)
U = PolygonBeam(
    points=((0, 0), (0.6, 0), (0.6, 0.5), (0.5, 0.5), (0.5, 0.1), (0.1, 0.1), (0.1, 0.5), (0, 0.5))
)


@pytest.mark.parametrize("section", [RECTANGLE, TEE, HEB, replace(TEE, web=1.2)])
def test_outline_has_the_area_of_the_parts(section: BeamSection):
    assert_allclose(section.area, sum(p.width * p.height for p in section.parts), atol=ATOL)
    zs = [z for _, z in section.outline[0]]
    assert_allclose((min(zs), max(zs)), (-section.height / 2, section.height / 2), atol=ATOL)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]


def test_polygon():
    assert_allclose(BOX.area, 0.8 * 0.8 - 0.4 * 0.5, atol=ATOL)
    assert BOX.parts == ()
    assert BOX.contains(0.3, 0.0)
    assert BOX.contains(0.0, 0.1)
    assert not BOX.contains(0.0, 0.4)
    # The direction in which the corners are given does not matter.
    turned = replace(BOX, points=tuple(reversed(BOX.points)), holes=(BOX.holes[0][::-1],))
    assert_allclose(turned.area, BOX.area, atol=ATOL)


@pytest.mark.parametrize(
    "make",
    [
        lambda: PolygonBeam(points=((0, 0), (1, 0))),
        lambda: PolygonBeam(points=((0, 0), (1, 1), (1, 0), (0, 1))),
        lambda: PolygonBeam(points=((0, 0), (1, 0), (1, 1), (0, 0))),
        lambda: PolygonBeam(points=((0, 0), (1, 0), (2, 0))),
        lambda: replace(BOX, holes=(((0, 0.7), (0, 0.9), (0.1, 0.8)),)),
        lambda: replace(TEE, web=1.3),
        lambda: replace(TEE, flange=0.6),
        lambda: Row(face="left", distance=0.05, side=0.05),  # pyright: ignore[reportArgumentType]
        lambda: Row(face="top", distance=0.0, side=0.05),
        lambda: Around(distance=-0.1),
        lambda: Between(start=(0.0, 0.0), end=(0.0,)),  # pyright: ignore[reportArgumentType]
        lambda: At(points=()),
        lambda: Taper((((0, 0), "a"),)),
        lambda: Taper((((0, 0), "a"), ((0, 0, 0), "b"))),
        lambda: ParabolaRectangle(peak=0.004),
        lambda: StressStrain(points=((0.0, 0.0), (0.0, 1.0)), compression=0.1),
        lambda: Concrete(fc=30.0, curve="ec2"),  # pyright: ignore[reportArgumentType]
    ],
)
def test_bad_values_are_rejected(make: Callable[[], object]):
    with pytest.raises(SpecError):
        make()


def test_row_follows_the_width_at_its_height():
    low, high = (
        Row(face="bottom", distance=0.05, side=0.05),
        Row(face="top", distance=0.05, side=0.1),
    )
    assert_allclose(low.positions(TEE, 3), [(-0.1, -0.25), (0, -0.25), (0.1, -0.25)], atol=ATOL)
    assert_allclose(high.positions(TEE, 2), [(-0.5, 0.25), (0.5, 0.25)], atol=ATOL)
    assert_allclose(low.positions(TEE, 1), [(0.0, -0.25)], atol=ATOL)
    # The sides of the box slope 1 in 4.
    assert_allclose(low.positions(BOX, 2), [(-0.2625, 0.05), (0.2625, 0.05)], atol=ATOL)
    # Where the flange starts, the row keeps to the web.
    junction = Row(face="top", distance=0.15, side=0.05)
    assert_allclose(junction.positions(TEE, 2), [(-0.1, 0.15), (0.1, 0.15)], atol=ATOL)


@pytest.mark.parametrize(
    ("row", "section", "message"),
    [
        (Row(face="top", distance=0.1, side=0.02), U, "crosses a gap"),
        (Row(face="top", distance=0.9, side=0.02), U, "outside the section"),
        (Row(face="bottom", distance=0.1, side=0.2), RECTANGLE, "no room"),
        (Row(face="bottom", distance=0.4, side=0.02), BOX, "crosses a gap"),
        (Around(distance=0.2), RECTANGLE, "room"),
        (At(points=((0, 0),)), RECTANGLE, "for 1 points"),
    ],
)
def test_bars_without_a_place(row: Row, section: BeamSection, message: str):
    with pytest.raises(SpecError, match=message):
        row.positions(section, 2)


def test_around_a_rectangle():
    cage = Around(distance=0.05)
    corners = cage.positions(RECTANGLE, 4)
    assert_allclose(corners, [(-0.1, -0.2), (0.1, -0.2), (0.1, 0.2), (-0.1, 0.2)], atol=ATOL)
    # The next bars go to the long sides, then to all.
    six = cage.positions(RECTANGLE, 6)
    assert_allclose([p for p in six if p not in corners], [(0.1, 0.0), (-0.1, 0.0)], atol=ATOL)
    eight = cage.positions(RectangularBeam(width=0.4, height=0.4), 8)
    assert {(round(abs(y), 9), round(abs(z), 9)) for y, z in eight} == {
        (0.15, 0.15),
        (0.15, 0.0),
        (0.0, 0.15),
    }
    with pytest.raises(SpecError, match="4 corners"):
        cage.positions(RECTANGLE, 3)


def test_around_a_tee_keeps_the_distance():
    points = Around(distance=0.04).positions(TEE, 14)
    # Six corners point outwards; the two between web and flange do not need a bar.
    assert len(points) == 14
    assert all(TEE.contains(*p) for p in points)
    assert (0.11, -0.26) in {(round(y, 9), round(z, 9)) for y, z in points}
    (y, z), *_ = points
    assert min(abs(z + 0.3), abs(abs(y) - 0.15)) == pytest.approx(0.04)


def test_blend():
    low = replace(TEE, height=0.4, offset=-0.2)
    middle = blend(replace(TEE, offset=-0.3), low, 0.25)
    assert_allclose((middle.height, middle.offset, middle.web), (0.55, -0.275, 0.3), atol=ATOL)
    assert blend(TEE, low, 0.0) is TEE
    assert blend(TEE, low, 1.0) is low
    wide = replace(BOX, points=tuple((2 * y, z) for y, z in BOX.points))
    assert_allclose(blend(BOX, wide, 0.5).points[0], (-0.45, 0.0), atol=ATOL)
    assert_allclose(blend(BOX, wide, 0.5).holes, BOX.holes, atol=ATOL)


def test_sections_that_do_not_match():
    assert same_shape(TEE, RECTANGLE) is not None
    assert same_shape(BOX, replace(BOX, holes=())) is not None
    assert same_shape(BOX, U) is not None
    assert same_shape(TEE, replace(TEE, up=(0, 0, 1))) is not None
    assert same_shape(TEE, replace(TEE, height=1.0)) is None
    with pytest.raises(ValueError, match="different kinds"):
        blend(TEE, RECTANGLE, 0.5)


def test_place_along_a_taper():
    line = Taper((((0, 0), "a"), ((2, 0), "b"), ((2, 4), "c")))
    assert line.locate((-1.0, 1.0)) == (0, 0.0)
    assert line.locate((0.5, 0.0)) == (0, 0.25)
    assert line.locate((5.0, 1.0)) == (1, 0.25)
    assert line.locate((2.0, 9.0)) == (1, 1.0)
    across = Taper((((0, 0), "a"), ((2, 0), "b")))
    assert across.locate((1.0, 50.0)) == (0, 0.5)


def test_partial_factors_scale_the_points_of_a_curve():
    curve = StressStrain(points=((-0.01, -30.0), (0.0, 0.0), (0.01, 3.0)), compression=0.0035)
    design = ConcretePartialFactors(fc=1.5, ft=2.0).design(Concrete(fc=30.0, ft=3.0, curve=curve))
    assert isinstance(design, Concrete)
    assert isinstance(design.curve, StressStrain)
    assert_allclose(design.curve.points, [(-0.01, -20.0), (0.0, 0.0), (0.01, 1.5)], atol=ATOL)
    named = Concrete(fc=30.0, curve=ParabolaRectangle())
    design = ConcretePartialFactors(fc=1.5).design(named)
    assert isinstance(design, Concrete)
    assert design.curve == ParabolaRectangle()
    steel = SteelPartialFactors(fy=1.25, fyc=1.0).design(Steel(fy=500.0, curve=curve))
    assert isinstance(steel, Steel)
    assert isinstance(steel.curve, StressStrain)
    assert_allclose(steel.curve.points[2][1], 2.4, atol=ATOL)
    assert math.isclose(steel.fy, 400.0)
