from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_array_equal
from shapemesh import Box, ElementType, Line, Mesh, MeshSettings, Rectangle, Vec3, build

from fespec import (
    AllOf,
    AnalysisKind,
    Bar,
    Carrier,
    Concrete,
    Dof,
    Domain,
    Formulation,
    Label,
    ModelSpec,
    Registries,
    Slots,
    SmearedReinforcement,
    Steel,
    Support,
    ValidationError,
    resolve,
    validate,
)

from .conftest import DISC, PLATE, R1_HALF, r1_mesh


def _codes(
    spec: ModelSpec, mesh: Mesh, regs: Registries
) -> list[tuple[str, tuple[str | int, ...]]]:
    return [(i.code, i.ref) for i in validate(spec, mesh, registries=regs)]


def test_r1_tables_match_the_mesh(r1: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r1, r1m, registries=regs)
    (plate,) = model.domains
    assert plate.name == "plate"
    assert plate.formulation is PLATE
    assert plate.section is None
    assert list(plate.blocks) == [ElementType.TRI3]
    table = plate.blocks[ElementType.TRI3]
    view = r1m.blocks_by_type()[ElementType.TRI3]
    # All TRI3, connectivity in node rows.
    assert_array_equal(table.rows, np.arange(len(view.element_tags)))
    assert_array_equal(table.connectivity, view.connectivity)
    assert_array_equal(table.tags, view.element_tags)
    assert set(table.entity_tags.tolist()) == {
        e for _, e in r1m.physical_group("domain", 2).entities
    }
    assert model.nodes.shape == (r1m.num_nodes, 3)
    assert not model.nodes.flags.writeable
    assert model.report.errors == ()


def test_r3_tables_and_overlays(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    beam = model.domain("beam")
    assert list(beam.blocks) == [ElementType.TRI6]
    assert beam.blocks[ElementType.TRI6].connectivity.shape[1] == 6
    assert beam.section == r3.sections["t200"]
    assert [o.name for o in model.overlays] == ["h_bars", "v_bars"]
    for overlay in model.overlays:
        (host,) = overlay.blocks
        assert host == "beam"
        assert_array_equal(
            overlay.blocks["beam"][ElementType.TRI6].rows, beam.blocks[ElementType.TRI6].rows
        )
        assert overlay.material == r3.materials["B500"]
    with pytest.raises(KeyError):
        model.domain("nope")


def test_tables_share_mesh_data(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    beam = model.domain("beam").blocks[ElementType.TRI6]
    source = model.index.tables[ElementType.TRI6]
    assert beam.source is source
    for overlay in model.overlays:
        assert overlay.blocks["beam"][ElementType.TRI6].source is source
    assert beam.connectivity is beam.connectivity  # gathered once, then cached
    assert not beam.connectivity.flags.writeable
    assert_array_equal(beam.connectivity, source.connectivity[beam.rows])
    assert source.nodes is model.nodes


def test_table_helpers(r3: ModelSpec, r3m_halves: Mesh, regs: Registries):
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    right = Domain(
        target=Label("beam", 2) - Label("left_half", 2),
        formulation=DISC.name,
        material="C30",
        section="t200",
    )
    model = resolve(r3.with_(domains={"left": left, "right": right}), r3m_halves, registries=regs)
    seen = [(d.name, t, table.count) for d, t, table in model.elements()]
    assert [(n, t) for n, t, _ in seen] == [("left", ElementType.TRI6), ("right", ElementType.TRI6)]
    assert [c for *_, c in seen] == [d.count for d in model.domains]
    table = model.domain("left").blocks[ElementType.TRI6]
    xe = table.coordinates
    assert xe.shape == (table.count, 6, 3)
    assert_array_equal(xe, model.nodes[table.connectivity])
    first = table.subset(np.arange(3))
    assert first.source is table.source
    assert_array_equal(first.tags, table.tags[:3])
    upper = table.subset(xe[:, :, 1].mean(axis=1) > 0.5)
    assert_array_equal(upper.rows, table.rows[xe[:, :, 1].mean(axis=1) > 0.5])


def test_label_missing_and_wrong_dim(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.with_item(
        "domains",
        "beam",
        Domain(target="bean", formulation=DISC.name, material="C30", section="t200"),
    ).with_item("supports", "shear", Support(target=Label("beam", 1), restrained=("uy",)))
    codes = _codes(spec, r3m, regs)
    assert ("label.missing", ("domains", "beam", "target")) in codes
    assert ("label.dim", ("supports", "shear", "target")) in codes
    issue = next(i for i in validate(spec, r3m, registries=regs) if i.code == "label.dim")
    assert "exists in dims [2], not in dim 1" in issue.message
    assert issue.labels == ("beam",)


def test_resolve_raises_with_all_issues(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.with_item(
        "domains",
        "beam",
        Domain(target="bean", formulation=DISC.name, material="C30", section="t200"),
    )
    with pytest.raises(ValidationError) as info:
        resolve(spec, r3m, registries=regs)
    codes = {i.code for i in info.value.report}
    assert codes == {"label.missing", "overlay.outside"}


def test_spec_errors_stop_before_the_mesh(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.without_item("materials", "C30")
    with pytest.raises(ValidationError) as info:
        resolve(spec, r3m, registries=regs)
    assert [i.code for i in info.value.report.errors] == ["ref.dangling"]


def test_overlap_and_gap_list_tags(r3: ModelSpec, r3m_halves: Mesh, regs: Registries):
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    spec = r3.with_(domains={"beam": r3.domains["beam"], "left": left})
    issues = validate(spec, r3m_halves, registries=regs).errors
    overlap = next(i for i in issues if i.code == "domain.overlap")
    assert overlap.ref == ("domains", "left", "target")
    assert "['beam']" in overlap.message
    assert 0 < len(overlap.tags) <= 20
    gap_spec = r3.with_(domains={"left": left})
    gap = next(
        i for i in validate(gap_spec, r3m_halves, registries=regs).errors if i.code == "domain.gap"
    )
    assert "TRI6" in gap.message
    assert gap.tags


_BAR = Formulation(
    name="test.bar.line3",
    dim=1,
    element_types=frozenset({ElementType.LINE3}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY), Carrier.EDGE: Slots(Dof.UX, Dof.UY)},
    material_kinds=frozenset({"steel"}),
    section_kinds=frozenset({"bar"}),
    plane="xy",
)


def _bars_in_beam(r3: ModelSpec, *, with_beam: bool) -> tuple[ModelSpec, Mesh]:
    mesh = build(
        shapes=[
            Rectangle(origin=Vec3(0, 0), dx=4.0, dy=2.0, label="beam"),
            Line(start=Vec3(0.2, 0.2), end=Vec3(3.8, 0.2), label="bars"),
        ],
        settings=MeshSettings(0.5, order=2),
    )
    bars = Domain(target="bars", formulation=_BAR.name, material="B500", section="bar16")
    domains = {"beam": r3.domains["beam"], "bars": bars} if with_beam else {"bars": bars}
    spec = r3.with_(
        overlays=r3.overlays if with_beam else {},
        sections={**r3.sections, "bar16": Bar(area=2.01e-4)},
        domains=domains,
        supports={},
        load_cases={},
        combinations={},
        analyses={},
    )
    return spec, mesh


def test_gaps_are_checked_in_the_highest_dim_only(r3: ModelSpec, regs: Registries):
    regs.formulations.register(_BAR)
    spec, mesh = _bars_in_beam(r3, with_beam=True)
    # The unlabelled boundary lines (dim 1) are not gaps: dim 2 is the highest.
    model = resolve(spec, mesh, registries=regs)
    bars = model.domain("bars").blocks[ElementType.LINE3]
    beam = model.domain("beam").blocks[ElementType.TRI6]
    # A bar meshed into the beam shares the beam's vertex and edge DOFs.
    bar_edges = model.topology.elements[ElementType.LINE3].edges[bars.rows]
    beam_edges = model.topology.elements[ElementType.TRI6].edges[beam.rows]
    assert np.isin(bar_edges, beam_edges).all()
    assert model.dof_layout.carriers[Carrier.EDGE].table.shape[0] == len(model.topology.edges)
    # Without the beam, dim 1 is the highest and the boundary lines are gaps.
    alone, _ = _bars_in_beam(r3, with_beam=False)
    codes = {i.code for i in validate(alone, mesh, registries=regs).errors}
    assert "domain.gap" in codes


def test_split_domains_cover_exactly(r3: ModelSpec, r3m_halves: Mesh, regs: Registries):
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    right = Domain(
        target=Label("beam", 2) - Label("left_half", 2),
        formulation=DISC.name,
        material="C30",
        section="t200",
    )
    model = resolve(r3.with_(domains={"left": left, "right": right}), r3m_halves, registries=regs)
    rows = [d.blocks[ElementType.TRI6].rows for d in model.domains]
    total = len(r3m_halves.blocks_by_type()[ElementType.TRI6].element_tags)
    assert sum(len(r) for r in rows) == total
    assert not set(rows[0].tolist()) & set(rows[1].tolist())
    # Overlays split by host domain.
    assert [list(o.blocks) for o in model.overlays] == [["left", "right"], ["left", "right"]]


def test_overlay_outside_accepting_domain(r3: ModelSpec, r3m_halves: Mesh, regs: Registries):
    plain = replace(DISC, name="test.disc.plain", overlay_kinds=frozenset[str]())
    regs.formulations.register(plain)
    kind = AnalysisKind(name="test.fela", formulations=frozenset({DISC.name, plain.name}))
    regs.analyses.register(kind, replace=True)
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    right = Domain(target="right_half", formulation=plain.name, material="C30", section="t200")
    spec = r3.with_(domains={"left": left, "right": right})
    codes = _codes(spec, r3m_halves, regs)
    assert ("overlay.outside", ("overlays", "h_bars")) in codes


def test_element_type_not_accepted(r1: ModelSpec, regs: Registries):
    codes = _codes(r1, r1_mesh(order=2), regs)
    assert ("element_type.not_accepted", ("domains", "plate", "target")) in codes


def test_plane_check(r1: ModelSpec, regs: Registries):
    issues = validate(r1, r1_mesh(z=1.0), registries=regs).errors
    assert [i.code for i in issues] == ["domain.plane"]
    assert issues[0].tags


def test_empty_selection(r3: ModelSpec, r3m: Mesh, regs: Registries):
    empty = AllOf(Label("shear_support", 1), Label("symm_support", 1))
    spec = r3.with_item("supports", "shear", Support(target=empty, restrained=("uy",)))
    assert ("selection.empty", ("supports", "shear", "target")) in _codes(spec, r3m, regs)


def test_validate_without_mesh_skips_mesh_stage(r3: ModelSpec, regs: Registries):
    spec = r3.with_item(
        "domains",
        "beam",
        Domain(target="bean", formulation=DISC.name, material="C30", section="t200"),
    )
    assert validate(spec, registries=regs).ok


def test_select_any_selector(r1: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r1, r1m, registries=regs)
    (tri,) = model.select(Label("domain", 2)).values()
    assert_array_equal(tri.rows, model.domain("plate").blocks[ElementType.TRI3].rows)
    edges = model.select(Label("edge12", 1) | Label("edge23", 1))
    assert list(edges) == [ElementType.LINE2]
    top = model.select(Label("edge12", 1))[ElementType.LINE2]
    assert top.count < edges[ElementType.LINE2].count
    np.testing.assert_allclose(top.coordinates[:, :, 1], R1_HALF)
    assert model.select(Label("edge12", 1) - Label("edge12", 1)) == {}
    with pytest.raises(KeyError, match="missing"):
        model.select(Label("missing", 1))


SOLID = Formulation(
    name="test.solid.tet4",
    dim=3,
    element_types=frozenset({ElementType.TET4}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ)},
    material_kinds=frozenset({"concrete"}),
    overlay_kinds=frozenset({"smeared_reinforcement"}),
)


@pytest.mark.parametrize(("direction", "ok"), [((0.0, 0.0, 2.0), True), (None, False)])
def test_reinforcement_in_a_solid_needs_a_direction(
    regs: Registries, direction: tuple[float, ...] | None, ok: bool
):
    regs.formulations.register(SOLID)
    mesh = build(
        shapes=[Box(origin=Vec3(0, 0, 0), dx=1.0, dy=1.0, dz=1.0, label="block")],
        settings=MeshSettings(1.0),
    )
    spec = ModelSpec(
        materials={"C30": Concrete(fc=30.0), "B500": Steel(fy=500.0)},
        domains={"block": Domain(target="block", formulation=SOLID.name, material="C30")},
        overlays={
            "ties": SmearedReinforcement(
                target="block", material="B500", rho=0.01, direction=direction
            )
        },
        supports={"all": Support.pinned(Label("block", 3))},
    )
    expected = [] if ok else [("overlay.direction", ("overlays", "ties", "direction"))]
    assert _codes(spec, mesh, regs) == expected


def test_reinforcement_in_the_xy_plane_must_stay_in_it(r3: ModelSpec, r3m: Mesh, regs: Registries):
    def with_direction(*direction: float) -> ModelSpec:
        layer = replace(r3.overlays["h_bars"], direction=direction)
        return r3.with_item("overlays", "h_bars", layer)

    assert _codes(with_direction(1.0, 1.0), r3m, regs) == []
    assert _codes(with_direction(1.0, 0.0, 0.1), r3m, regs) == [
        ("overlay.direction", ("overlays", "h_bars", "direction"))
    ]
