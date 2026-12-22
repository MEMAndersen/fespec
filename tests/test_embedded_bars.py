"""Embedded bars: spec, rules, segments and design values (S9, docs/18-couplings.md)."""

import json
import math
from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from shapemesh import Box, ElementType, Mesh, MeshSettings, Vec3, build

from fespec import (
    Bar,
    BarEnd,
    Bond,
    BondPartialFactors,
    Carrier,
    Concrete,
    ConcretePartialFactors,
    Dof,
    Domain,
    EmbeddedBar,
    Formulation,
    ModelSpec,
    PartialFactorSet,
    Registries,
    ResolvedEmbeddedBar,
    Slots,
    SpecError,
    Steel,
    SteelPartialFactors,
    ValidationError,
    resolve,
    validate,
)
from fespec.constraints import kinematic_constraints
from fespec.io import spec_from_dict, spec_to_dict

from .conftest import DISC, r4_spec, r5_mesh, r5_spec

RTOL = 1e-12
ATOL = 1e-9
SOLID = Formulation(
    name="test.solid.tet10",
    dim=3,
    element_types=frozenset({ElementType.TET10}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ)},
    material_kinds=frozenset({"concrete"}),
)
TRUSS = Formulation(
    name="test.truss.line3",
    dim=1,
    element_types=frozenset({ElementType.LINE3}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY)},
    material_kinds=frozenset({"steel"}),
)


def _bar(*points: tuple[float, ...], hosts: tuple[str, ...] = ("beam",)) -> EmbeddedBar:
    return EmbeddedBar(points=points, hosts=hosts, material="B500", section="2d20", bond="ribbed")


def _with_bar(bar: EmbeddedBar) -> ModelSpec:
    return r4_spec().with_(couplings={"tie": bar})


def _halves(bar: EmbeddedBar) -> ModelSpec:
    beam = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    return _with_bar(bar).with_(
        domains={"left": beam, "right": replace(beam, target="right_half")}, overlays={}
    )


def _resolved(spec: ModelSpec, mesh: Mesh, regs: Registries) -> ResolvedEmbeddedBar:
    (bar,) = resolve(spec, mesh, registries=regs).embedded_bars
    return bar


def _codes(spec: ModelSpec, mesh: Mesh | None, regs: Registries) -> set[str]:
    return {issue.code for issue in validate(spec, mesh, registries=regs).errors}


def _check_segments(bar: ResolvedEmbeddedBar) -> None:
    """Segments join up, and every host maps its parametric ends back to the segment ends."""
    assert_allclose(bar.points[1:, 0], bar.points[:-1, 1], atol=ATOL)
    assert_allclose(bar.lengths, np.linalg.norm(np.diff(bar.points, axis=1)[:, 0], axis=1))
    assert_allclose(np.diff(bar.stations), bar.lengths, atol=ATOL)
    primary = np.zeros(bar.count, dtype=int)
    for tables in bar.blocks.values():
        for hosts in tables.values():
            np.add.at(primary, hosts.segments[hosts.primary], 1)
            # Simplex corners are the first dim + 1 nodes.
            weights = np.concatenate([1.0 - hosts.xi.sum(axis=2, keepdims=True), hosts.xi], axis=2)
            corners = hosts.elements.coordinates[:, : weights.shape[2]]
            mapped = np.einsum("nek,nkj->nej", weights, corners)
            assert_allclose(mapped, bar.points[hosts.segments], atol=ATOL)
            assert (weights > -ATOL).all()
    assert_array_equal(primary, 1)


# -- spec items ---------------------------------------------------------------


def test_bar_ends_are_free_by_default():
    bar = _bar((0, 0), (1, 0))
    assert (bar.start, bar.end) == (BarEnd.FREE, BarEnd.FREE)
    assert bar.points == ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))


def test_embedded_bar_checks_its_fields():
    good = _bar((0, 0), (1, 0))
    with pytest.raises(SpecError, match="two or more"):
        replace(good, points=((0.0, 0.0),))
    with pytest.raises(SpecError, match="same point"):
        replace(good, points=((0.0, 0.0), (0.0, 0.0), (1.0, 0.0)))
    with pytest.raises(SpecError, match="hosts must not be empty"):
        replace(good, hosts=())
    with pytest.raises(SpecError, match="hosts must be a tuple"):
        replace(good, hosts="beam")
    with pytest.raises(SpecError, match="'free', 'anchored'"):
        replace(good, end="hooked")


def test_bar_section_perimeter():
    assert_allclose(Bar.round(0.02).area, math.pi * 0.01**2, rtol=RTOL)
    # Without a perimeter the section counts as one round bar.
    assert_allclose(Bar(area=math.pi * 0.01**2).bond_perimeter, math.pi * 0.02, rtol=RTOL)
    three = Bar.round(0.02, count=3)
    assert_allclose(three.area, 3 * math.pi * 0.01**2, rtol=RTOL)
    assert_allclose(three.bond_perimeter, 3 * math.pi * 0.02, rtol=RTOL)
    with pytest.raises(SpecError, match="count"):
        Bar.round(0.02, count=0)
    with pytest.raises(SpecError, match=r"Bar\.perimeter"):
        Bar(area=1.0, perimeter=0.0)


def test_bond_strength_must_be_positive():
    with pytest.raises(SpecError, match=r"Bond\.fb"):
        Bond(fb=0.0)


def test_embedded_bar_round_trip(regs: Registries):
    spec = r4_spec()
    doc = spec_to_dict(spec)
    assert spec_from_dict(json.loads(json.dumps(doc)), registries=regs) == spec
    assert doc["couplings"]["tie"]["end"] == "anchored"
    assert "start" not in doc["couplings"]["tie"]


# -- spec rules ---------------------------------------------------------------


def test_references_of_a_bar(regs: Registries):
    bad = replace(_bar((0, 0), (1, 0), hosts=("web",)), material="x", section="y", bond="z")
    report = validate(_with_bar(bad), registries=regs)
    refs = {i.ref for i in report.errors if i.code == "ref.dangling"}
    assert refs == {("couplings", "tie", f) for f in ("hosts", "material", "section", "bond")}


@pytest.mark.parametrize(
    ("field", "name", "code"),
    [
        ("material", "ribbed", "material.kind"),
        ("bond", "B500", "material.kind"),
        ("section", "t200", "section.kind"),
    ],
)
def test_wrong_kinds_on_a_bar(field: str, name: str, code: str, regs: Registries):
    bad = replace(_bar((0, 0), (1, 0)), **{field: name})
    (issue,) = validate(_with_bar(bad), registries=regs).errors
    assert (issue.code, issue.ref) == (code, ("couplings", "tie", field))


def test_line_domains_cannot_host_a_bar(regs: Registries):
    regs.formulations.register(TRUSS)
    truss = Domain(target="top_edge", formulation=TRUSS.name, material="B500")
    spec = _with_bar(_bar((0, 2), (1, 2), hosts=("truss",))).with_item("domains", "truss", truss)
    assert "coupling.host_dim" in _codes(spec, None, regs)


def test_factor_set_must_cover_bond_and_steel(regs: Registries):
    spec = r4_spec()
    factors = PartialFactorSet(kinds=(ConcretePartialFactors.uniform(1.5),))
    spec = spec.with_(
        overlays={},
        factors={"uls": factors},
        analyses={"lb": replace(spec.analyses["lb"], factors="uls")},
    )
    messages = [i.message for i in validate(spec, registries=regs).warnings]
    assert len(messages) == 2
    assert "'B500'" in messages[0]
    assert "'ribbed'" in messages[1]


# -- segments -----------------------------------------------------------------


def test_r4_bar_segments(r3m: Mesh, regs: Registries):
    model = resolve(r4_spec(), r3m, registries=regs)
    (bar,) = model.embedded_bars
    assert model.couplings == (bar,)
    assert bar.count > 4
    _check_segments(bar)
    assert_allclose(bar.stations[-1], 3.95, rtol=RTOL)
    assert_allclose(bar.points[0, 0], (0.05, 0.13, 0.0), atol=ATOL)
    assert_allclose(bar.points[-1, 1], (4.0, 0.13, 0.0), atol=ATOL)
    assert isinstance(bar.material, Steel)
    assert bar.bond == Bond(fb=3.0)
    hosts = bar.blocks["beam"][ElementType.TRI6]
    assert np.isin(hosts.elements.rows, model.domain("beam").blocks[ElementType.TRI6].rows).all()
    assert not hosts.xi.flags.writeable
    assert "array(" not in repr(bar)
    # Bars add no components to the DOF layout.
    plain = resolve(r4_spec().with_(couplings={}), r3m, registries=regs)
    assert model.dof_layout.size == plain.dof_layout.size


def test_bent_bar_keeps_its_pieces(r3m: Mesh, regs: Registries):
    bar = _resolved(_with_bar(_bar((0.2, 0.2), (3.0, 0.2), (3.7, 1.8))), r3m, regs)
    _check_segments(bar)
    assert set(bar.pieces.tolist()) == {0, 1}
    assert_allclose(bar.lengths[bar.pieces == 0].sum(), 2.8, rtol=RTOL)
    assert_allclose(bar.lengths[bar.pieces == 1].sum(), math.hypot(0.7, 1.6), rtol=RTOL)


def test_bar_crosses_from_one_domain_to_the_next(r3m_halves: Mesh, regs: Registries):
    bar = _resolved(
        _halves(_bar((0.3, 0.63), (3.7, 0.71), hosts=("left", "right"))), r3m_halves, regs
    )
    _check_segments(bar)
    assert set(bar.blocks) == {"left", "right"}
    left = bar.blocks["left"][ElementType.TRI6].segments
    right = bar.blocks["right"][ElementType.TRI6].segments
    assert_allclose(bar.points[left.max(), 1, 0], 2.0, atol=ATOL)
    assert right.min() == left.max() + 1


def test_bar_on_element_edges_keeps_both_hosts(r3m_halves: Mesh, regs: Registries):
    # x = 2 is the line between the halves, so every segment has a host on either side.
    spec = _halves(_bar((2.0, 0.0), (2.0, 2.0), hosts=("left", "right")))
    bar = _resolved(spec, r3m_halves, regs)
    _check_segments(bar)
    left = bar.blocks["left"][ElementType.TRI6]
    right = bar.blocks["right"][ElementType.TRI6]
    assert_array_equal(left.segments, np.arange(bar.count))
    assert_array_equal(right.segments, np.arange(bar.count))
    assert_array_equal(left.primary, ~right.primary)
    one = left.subset(left.primary)
    assert_array_equal(one.segments, left.segments[left.primary])
    assert one.elements.count == len(one.xi) == int(left.primary.sum())


def test_bar_on_the_outer_edge_has_one_host(r3m: Mesh, regs: Registries):
    bar = _resolved(_with_bar(_bar((0, 0), (4, 0))), r3m, regs)
    _check_segments(bar)
    assert bar.blocks["beam"][ElementType.TRI6].primary.all()


def test_bar_outside_its_hosts(r3m: Mesh, r3m_halves: Mesh, regs: Registries):
    spec = _with_bar(_bar((3.0, 1.0), (4.5, 1.0)))
    with pytest.raises(ValidationError) as err:
        resolve(spec, r3m, registries=regs)
    (issue,) = err.value.report.errors
    assert (issue.code, issue.ref) == ("coupling.outside", ("couplings", "tie", "points"))
    assert "0.5 of the bar" in issue.message
    assert "(4.0, 1.0, 0.0) to (4.5, 1.0, 0.0)" in issue.message
    # In the mesh, but not in the listed host.
    spec = _halves(_bar((1.0, 1.0), (3.0, 1.0), hosts=("left",)))
    assert _codes(spec, r3m_halves, regs) == {"coupling.outside"}


def test_failed_host_is_reported_once(r3m: Mesh, regs: Registries):
    spec = r4_spec()
    missing = replace(spec.domains["beam"], target="nowhere")
    spec = spec.with_(domains={"beam": missing}, overlays={})
    refs = {i.ref[0] for i in validate(spec, r3m, registries=regs).errors}
    assert "couplings" not in refs


def test_bar_in_a_solid(regs: Registries):
    regs.formulations.register(SOLID)
    mesh = build(
        shapes=[Box(origin=Vec3(0, 0, 0), dx=2.0, dy=1.0, dz=1.0, label="cap")],
        settings=MeshSettings(0.5, order=2),
    )
    spec = ModelSpec(
        materials={"C30": Concrete(fc=30.0), "B500": Steel(fy=500.0), "ribbed": Bond(fb=3.0)},
        sections={"2d20": Bar.round(0.02, count=2)},
        domains={"cap": Domain(target="cap", formulation=SOLID.name, material="C30")},
        couplings={
            "tie": _bar((0.1, 0.2, 0.15), (1.9, 0.2, 0.15), (1.9, 0.8, 0.9), hosts=("cap",))
        },
    )
    bar = _resolved(spec, mesh, regs)
    _check_segments(bar)
    assert bar.blocks["cap"][ElementType.TET10].xi.shape[2] == 3


# -- with the rest of the model -----------------------------------------------


def test_design_values_reach_the_bar(r3m: Mesh, regs: Registries):
    spec = r4_spec()
    factors = PartialFactorSet(
        kinds=(
            ConcretePartialFactors.uniform(1.5),
            SteelPartialFactors.uniform(1.15),
            BondPartialFactors(fb=1.5),
        )
    )
    spec = spec.with_(
        factors={"uls": factors}, analyses={"lb": replace(spec.analyses["lb"], factors="uls")}
    )
    model = resolve(spec, r3m, registries=regs)
    (bar,) = model.for_analysis("lb").embedded_bars
    assert isinstance(bar.material, Steel)
    assert bar.bond is not None
    assert_allclose((bar.material.fy, bar.bond.fb), (500.0 / 1.15, 2.0), rtol=RTOL)
    assert bar.points is model.embedded_bars[0].points
    assert model.embedded_bars[0].bond == Bond(fb=3.0)


def test_unlimited_bond(r3m: Mesh, regs: Registries):
    spec = _with_bar(replace(_bar((1, 1), (3, 1)), bond=None))
    model = resolve(spec, r3m, registries=regs)
    assert model.embedded_bars[0].bond is None
    assert model.for_analysis("lb").embedded_bars[0].bond is None


def test_bar_next_to_a_kinematic_coupling(regs: Registries):
    r5 = r5_spec()
    tie = r4_spec()
    spec = r5.with_(
        materials=tie.materials,
        sections=tie.sections,
        couplings={"tie": tie.couplings["tie"], **r5.couplings},
    )
    mesh = r5_mesh()
    model = resolve(spec, mesh, registries=regs)
    assert [c.name for c in model.couplings] == ["tie", "joint"]
    assert [c.name for c in model.kinematic_couplings] == ["joint"]
    rows = kinematic_constraints(model)
    assert set(rows.coupling.tolist()) == {1}
    assert rows.n_rows == kinematic_constraints(resolve(r5, mesh, registries=regs)).n_rows
