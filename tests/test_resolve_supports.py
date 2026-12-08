from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from shapemesh import Circle, Disk, Line, Mesh, MeshSettings, Rectangle, Vec3, build

from fespec import (
    AnalysisKind,
    Basis,
    Carrier,
    Dof,
    Domain,
    Label,
    ModelSpec,
    Normal,
    Registries,
    ResolvedModel,
    Slots,
    Support,
    resolve,
    validate,
)

from .conftest import DISC

ATOL = 1e-12
PLATE6 = replace(
    DISC,
    name="test.plate.tri6",
    dofs={
        Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY),
        Carrier.EDGE: Slots(Dof.UZ, Dof.RX, Dof.RY),
    },
    section_kinds=frozenset[str](),
    overlay_kinds=frozenset[str](),
)
LOCAL = replace(DISC, name="test.disc.local", dofs={Carrier.VERTEX: Slots(Dof.UN, Dof.UT1)})


@pytest.fixture
def regs2(regs: Registries) -> Registries:
    regs.formulations.register(PLATE6)
    regs.formulations.register(LOCAL)
    names = frozenset({DISC.name, PLATE6.name, LOCAL.name, "test.plate.tri3"})
    regs.analyses.register(AnalysisKind(name="test.fela", formulations=names), replace=True)
    return regs


def _nodes(mesh: Mesh, name: str, dim: int) -> np.ndarray:
    return mesh.node_indices_in_group(name, dim)


def _dof_nodes(model: ResolvedModel) -> np.ndarray:
    """Node row of every DOF of a TRI6 Lagrange layout: vertices, then edge midside nodes."""
    owner = np.full(model.dof_layout.size, -1, dtype=np.intp)
    vert = model.dof_layout.carriers[Carrier.VERTEX].table
    rows = np.broadcast_to(np.arange(len(vert))[:, None, None], vert.shape)
    owner[vert[vert >= 0]] = rows[vert >= 0]
    lay = model.dof_layout.carriers.get(Carrier.EDGE)
    if lay is not None:
        mid = model.nodes[model.topology.edges].mean(axis=1)
        dist = np.linalg.norm(model.nodes[None, :, :] - mid[:, None, :], axis=2)
        node = np.argmin(dist, axis=1)
        rows = np.broadcast_to(node[:, None, None], lay.table.shape)
        owner[lay.table[lay.table >= 0]] = rows[lay.table >= 0]
    return owner


def _vertex_dofs(model: ResolvedModel, rows: np.ndarray, comp: str) -> np.ndarray:
    return model.dof_layout.dofs(Carrier.VERTEX, rows, comp).ravel()


def test_r1_layout_and_supports(r1: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r1, r1m, registries=regs)
    layout = model.dof_layout
    assert layout.components == ("uz", "rx", "ry")
    assert list(layout.carriers) == [Carrier.VERTEX]
    assert layout.size == 3 * r1m.num_nodes
    assert layout.dof(Carrier.VERTEX, 0, "uz") == 0
    assert layout.dof(Carrier.VERTEX, 1, "ry") == 5
    with pytest.raises(KeyError):
        layout.dof(Carrier.VERTEX, 0, "ux")
    simple = np.union1d(_nodes(r1m, "edge01", 1), _nodes(r1m, "edge30", 1))
    expected = np.concatenate(
        (
            _vertex_dofs(model, simple, "uz"),
            _vertex_dofs(model, _nodes(r1m, "edge23", 1), "ry"),
            _vertex_dofs(model, _nodes(r1m, "edge12", 1), "rx"),
        )
    )
    assert_array_equal(model.supports.restrained, np.unique(expected))
    assert model.supports.prescribed.size == 0
    assert model.supports.projections == ()


def test_r3_supports(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    layout = model.dof_layout
    assert layout.components == ("ux", "uy")
    assert list(layout.carriers) == [Carrier.VERTEX, Carrier.EDGE]
    assert layout.size == 2 * r3m.num_nodes  # TRI6: one DOF pair per mesh node
    owner = _dof_nodes(model)
    assert np.all(owner >= 0)
    assert len(np.unique(owner)) == r3m.num_nodes
    restrained = model.supports.restrained
    supported = np.union1d(_nodes(r3m, "shear_support", 1), _nodes(r3m, "symm_support", 1))
    assert_array_equal(np.unique(owner[restrained]), supported)
    assert len(restrained) == len(supported)


def _mixed(r3: ModelSpec) -> ModelSpec:
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    right = Domain(target="right_half", formulation=PLATE6.name, material="C30")
    return r3.with_(domains={"left": left, "right": right}, overlays={})


def test_layout_is_union_at_shared_nodes(r3: ModelSpec, r3m_halves: Mesh, regs2: Registries):
    plate6_concrete = replace(PLATE6, material_kinds=frozenset({"concrete"}))
    regs2.formulations.register(plate6_concrete, replace=True)
    model = resolve(_mixed(r3), r3m_halves, registries=regs2)
    layout = model.dof_layout
    assert layout.components == ("ux", "uy", "uz", "rx", "ry")
    vertex = layout.carriers[Carrier.VERTEX]
    corners = np.unique(model.topology.edges)
    left = np.intersect1d(_nodes(r3m_halves, "left_half", 2), corners)
    right = np.intersect1d(_nodes(r3m_halves, "right_half", 2), corners)
    shared = np.intersect1d(left, right)
    assert len(shared) > 0
    counts = (vertex.table >= 0).sum(axis=(1, 2))
    assert_array_equal(counts[shared], 5)
    assert_array_equal(counts[np.setdiff1d(left, shared)], 2)
    assert_array_equal(counts[np.setdiff1d(right, shared)], 3)
    assert layout.size == int(
        (vertex.table >= 0).sum() + (layout.carriers[Carrier.EDGE].table >= 0).sum()
    )
    row = vertex.table[shared[0], 0]
    assert_array_equal(np.diff(row), 1)


def test_component_missing_on_some_nodes(r3: ModelSpec, r3m_halves: Mesh, regs2: Registries):
    regs2.formulations.register(
        replace(PLATE6, material_kinds=frozenset({"concrete"})), replace=True
    )
    spec = _mixed(r3).with_item(
        "supports", "w", Support(target=Label("shear_support", 1), restrained=("uz",))
    )
    issues = validate(spec, r3m_halves, registries=regs2).errors
    assert [(i.code, i.ref) for i in issues] == [("support.component_missing", ("supports", "w"))]
    assert issues[0].tags
    skipped = spec.with_item("supports", "w", Support.clamped(Label("shear_support", 1)))
    assert validate(skipped, r3m_halves, registries=regs2).ok


def test_conflicts(r3: ModelSpec, r3m: Mesh, regs: Registries):
    edge = Label("shear_support", 1)
    spec = r3.with_item("supports", "settle", Support(target=edge, prescribed={"uy": 0.01}))
    codes = [i.code for i in validate(spec, r3m, registries=regs).errors]
    assert codes == ["support.conflict"]
    two = r3.with_(
        supports={
            "a": Support(target=edge, prescribed={"uy": 0.01}),
            "b": Support(target=edge, prescribed={"uy": 0.02}),
            "c": Support(target=edge, prescribed={"uy": 0.01}),
        }
    )
    issue = validate(two, r3m, registries=regs).errors[0]
    assert issue.code == "support.conflict"
    assert "['a', 'b', 'c']" in issue.message
    same = r3.with_(
        supports={
            "a": Support(target=edge, prescribed={"uy": 0.01}),
            "c": Support(target=edge, prescribed={"uy": 0.01}),
        }
    )
    model = resolve(same, r3m, registries=regs)
    assert_allclose(model.supports.prescribed_values, 0.01)
    assert len(model.supports.prescribed) == len(_nodes(r3m, "shear_support", 1))


@pytest.fixture(scope="module")
def disk_mesh() -> Mesh:
    return build(
        shapes=[
            Disk(center=Vec3(0, 0), radius=1.0, label="disk"),
            Circle(center=Vec3(0, 0), radius=1.0, label="rim"),
        ],
        settings=MeshSettings(0.25, order=2),
    )


def _disk_spec(r3: ModelSpec, **kw: object) -> ModelSpec:
    disk = Domain(target="disk", formulation=DISC.name, material="C30", section="t200")
    return r3.with_(
        domains={"disk": disk}, overlays={}, load_cases={}, combinations={}, analyses={}, **kw
    )


def test_normal_support_on_curved_boundary(r3: ModelSpec, disk_mesh: Mesh, regs: Registries):
    rim = Label("rim", 1)
    spec = _disk_spec(r3, frames={"n": Normal(of=rim)}, supports={"rim": Support.normal(rim, "n")})
    model = resolve(spec, disk_mesh, registries=regs)
    assert model.report.warnings == ()
    proj, proj_e = model.supports.projections
    assert proj.support == "rim"
    assert proj.component == "un"
    assert proj.carrier is Carrier.VERTEX
    assert proj_e.carrier is Carrier.EDGE
    owner = _dof_nodes(model)
    covered = np.union1d(proj.entities, owner[proj_e.dofs[proj_e.dofs >= 0]])
    assert_array_equal(covered, _nodes(disk_mesh, "rim", 1))
    for p, x in (
        (proj, model.nodes[proj.entities]),
        (proj_e, model.nodes[model.topology.edges[proj_e.entities]].mean(axis=1)),
    ):
        radial = x / np.linalg.norm(x, axis=1)[:, None]
        cos = np.einsum("ij,ij->i", p.directions, radial)
        assert_allclose(cos, 1.0, atol=1e-3)  # outward from the disk
        assert_array_equal(p.dofs[:, 2], -1)
        assert_allclose(p.values, 0.0)
    has_x = np.abs(proj.directions[:, 0]) > 0.0
    assert_array_equal(proj.dofs[has_x, 0], _vertex_dofs(model, proj.entities[has_x], "ux"))
    assert_array_equal(proj.dofs[~has_x, 0], -1)
    frame = model.frames["n"]
    axes = frame.axes_at(proj.entities)
    assert_allclose(axes[:, 2], np.tile([0.0, 0.0, 1.0], (len(proj.entities), 1)), atol=ATOL)
    flipped = _disk_spec(
        r3, frames={"n": Normal(of=rim, flip=True)}, supports={"rim": Support.normal(rim, "n")}
    )
    proj2 = resolve(flipped, disk_mesh, registries=regs).supports.projections[0]
    assert_allclose(proj2.directions, -proj.directions, atol=ATOL)


def test_kink_warning_on_rectangle_corners(r3: ModelSpec, r3m: Mesh, regs: Registries):
    edges = Label("shear_support", 1) | Label("top_edge", 1)
    spec = r3.with_(
        frames={"n": Normal(of=edges)}, supports={**r3.supports, "n": Support.normal(edges, "n")}
    )
    model = resolve(spec, r3m, registries=regs)
    (warning,) = model.report.warnings
    assert warning.code == "frame.kink"
    corner = r3m.node_indices_in_group("shear_support", 1)
    assert len(warning.tags) == 1
    assert warning.tags[0] in r3m.nodes.tags[np.intersect1d(corner, _nodes(r3m, "top_edge", 1))]


def test_frame_must_cover_support(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.with_(
        frames={"n": Normal(of=Label("top_edge", 1))},
        supports={**r3.supports, "s": Support.normal(Label("shear_support", 1), "n")},
    )
    assert ("frame.not_covering", ("supports", "s", "frame")) in [
        (i.code, i.ref) for i in validate(spec, r3m, registries=regs)
    ]


def test_basis_projection(r3: ModelSpec, r3m: Mesh, regs: Registries):
    s = 1 / np.sqrt(2)
    spec = r3.with_(
        frames={"skew": Basis(e1=(s, s))},
        supports={
            "skew": Support(target=Label("shear_support", 1), restrained=("ut1",), frame="skew")
        },
    )
    for proj in resolve(spec, r3m, registries=regs).supports.projections:
        expected = np.tile([-s, s, 0.0], (len(proj.entities), 1))
        assert_allclose(proj.directions, expected, atol=ATOL)


def test_surface_normal_frame(r1: ModelSpec, r1m: Mesh, regs: Registries):
    spec = r1.with_item("frames", "n", Normal(of=Label("domain", 2), ref=(0.0, 1.0)))
    frame = resolve(spec, r1m, registries=regs).frames["n"]
    assert frame.nodes is not None
    axes = frame.axes_at(frame.nodes)
    normal = axes[:, 0]
    assert_allclose(np.abs(normal[:, 2]), 1.0, atol=ATOL)
    assert_allclose(axes[:, 1], np.tile([0.0, 1.0, 0.0], (len(frame.nodes), 1)), atol=ATOL)
    assert_allclose(np.cross(axes[:, 0], axes[:, 1]), axes[:, 2], atol=ATOL)


def test_local_components_in_layout_are_fixed_directly(r3: ModelSpec, r3m: Mesh, regs2: Registries):
    spec = r3.with_(
        domains={
            "beam": Domain(target="beam", formulation=LOCAL.name, material="C30", section="t200")
        },
        frames={"n": Normal(of=Label("shear_support", 1))},
        supports={"s": Support.normal(Label("shear_support", 1), "n")},
        load_cases={},
        combinations={},
        analyses={},
    )
    model = resolve(spec, r3m, registries=regs2)
    assert model.dof_layout.components == ("un", "ut1")
    assert model.supports.projections == ()
    corners = np.intersect1d(_nodes(r3m, "shear_support", 1), np.unique(model.topology.edges))
    assert_array_equal(model.supports.restrained, _vertex_dofs(model, corners, "un"))


def test_curve_frame_must_lie_in_xy(r3: ModelSpec, regs: Registries):
    post = build(
        shapes=[Line(start=Vec3(0, 0, 0), end=Vec3(0, 0, 1), label="post")],
        settings=MeshSettings(0.5),
    )
    spec = r3.with_(frames={"n": Normal(of=Label("post", 1))})
    assert ("frame.plane", ("frames", "n", "of")) in [
        (i.code, i.ref) for i in validate(spec, post, registries=regs)
    ]


@pytest.fixture(scope="module")
def split_mesh() -> Mesh:
    """Two 2 x 2 squares side by side; the top edge is two lines drawn towards each other."""
    return build(
        shapes=[
            Rectangle(origin=Vec3(0, 0), dx=2.0, dy=2.0, label="left"),
            Rectangle(origin=Vec3(2, 0), dx=2.0, dy=2.0, label="right"),
            Line(start=Vec3(0, 2), end=Vec3(2, 2), label="top_a"),
            Line(start=Vec3(4, 2), end=Vec3(2, 2), label="top_b"),
            Line(start=Vec3(2, 0), end=Vec3(2, 2), label="mid"),
            Line(start=Vec3(0, 0), end=Vec3(0, 2), label="side"),
        ],
        settings=MeshSettings(0.5, order=2),
    )


def _split_spec(r3: ModelSpec, normal: Normal) -> ModelSpec:
    def half(target: str) -> Domain:
        return Domain(target=target, formulation=DISC.name, material="C30", section="t200")

    return r3.with_(
        domains={"left": half("left"), "right": half("right")},
        overlays={},
        supports={},
        load_cases={},
        combinations={},
        analyses={},
        frames={"n": normal},
    )


def _un(model: ResolvedModel) -> np.ndarray:
    return model.frames["n"].axes[:, 0]


def test_normal_points_away_from_the_domain_however_drawn(
    r3: ModelSpec, split_mesh: Mesh, regs: Registries
):
    top = Label("top_a", 1) | Label("top_b", 1)
    model = resolve(_split_spec(r3, Normal(of=top)), split_mesh, registries=regs)
    assert [w.code for w in model.report.warnings] == ["supports.none"]
    assert_allclose(_un(model), np.tile([0.0, 1.0, 0.0], (len(_un(model)), 1)), atol=ATOL)
    side = resolve(_split_spec(r3, Normal(of=Label("side", 1))), split_mesh, registries=regs)
    assert_allclose(_un(side)[:, 0], -1.0, atol=ATOL)
    flipped = resolve(_split_spec(r3, Normal(of=top, flip=True)), split_mesh, registries=regs)
    assert_allclose(_un(flipped), -_un(model), atol=ATOL)


def test_interior_curve_needs_outward_from(r3: ModelSpec, split_mesh: Mesh, regs: Registries):
    mid = Label("mid", 1)
    codes = [
        (i.code, i.ref)
        for i in validate(_split_spec(r3, Normal(of=mid)), split_mesh, registries=regs)
    ]
    assert ("frame.ambiguous", ("frames", "n")) in codes
    model = resolve(
        _split_spec(r3, Normal(of=mid, outward_from="left")), split_mesh, registries=regs
    )
    assert_allclose(_un(model)[:, 0], 1.0, atol=ATOL)
    model = resolve(
        _split_spec(r3, Normal(of=mid, outward_from="right")), split_mesh, registries=regs
    )
    assert_allclose(_un(model)[:, 0], -1.0, atol=ATOL)


def test_outward_from_must_touch_and_exist(r3: ModelSpec, split_mesh: Mesh, regs: Registries):
    wrong = _split_spec(r3, Normal(of=Label("side", 1), outward_from="right"))
    assert ("frame.outward_from", ("frames", "n", "outward_from")) in [
        (i.code, i.ref) for i in validate(wrong, split_mesh, registries=regs)
    ]
    dangling = _split_spec(r3, Normal(of=Label("side", 1), outward_from="nope"))
    assert ("ref.dangling", ("frames", "n", "outward_from")) in [
        (i.code, i.ref) for i in validate(dangling, registries=regs)
    ]


def test_curve_outside_every_domain_keeps_winding(
    r3: ModelSpec, split_mesh: Mesh, regs: Registries
):
    spec = _split_spec(r3, Normal(of=Label("top_a", 1))).with_(
        domains={
            "right": Domain(target="right", formulation=DISC.name, material="C30", section="t200")
        }
    )
    assert "frame.no_host" in [i.code for i in validate(spec, split_mesh, registries=regs)]
