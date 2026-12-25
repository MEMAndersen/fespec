from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from shapemesh import (
    Box,
    ElementType,
    Extrude,
    Line,
    Mesh,
    MeshSettings,
    Polygon,
    Vec3,
    build,
)

from fespec import (
    Basis,
    Carrier,
    Dof,
    Domain,
    Formulation,
    Label,
    LinearElastic,
    ModelSpec,
    Normal,
    PlateYieldMoments,
    Registries,
    ResolvedModel,
    Slots,
    SpecError,
    Support,
    resolve,
    validate,
)
from fespec.cells import reference_cell
from fespec.resolve.topology import _unique_ids, _unique_rows  # pyright: ignore[reportPrivateUsage]

from .conftest import DISC, PLATE

ATOL = 1e-12
LB_TRI3 = Formulation(
    name="test.disc.lb_tri3",
    dim=2,
    element_types=frozenset({ElementType.TRI3}),
    dofs={Carrier.EDGE: Slots(Dof.UN, Dof.UT1, count=2)},
    material_kinds=frozenset({"plate_yield_moments"}),
    plane="xy",
)
LB_ONE = replace(LB_TRI3, name="test.disc.lb_one", dofs={Carrier.EDGE: Slots(Dof.UN, Dof.UT1)})
BUBBLE = replace(
    PLATE,
    name="test.plate.bubble",
    dofs={Carrier.VERTEX: Slots(Dof.UZ), Carrier.CELL: Slots(Dof.UZ, Dof.RX)},
)
SOLID = Formulation(
    name="test.solid.tet10",
    dim=3,
    element_types=frozenset({ElementType.TET10}),
    dofs={
        Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ),
        Carrier.EDGE: Slots(Dof.UX, Dof.UY, Dof.UZ),
        Carrier.FACE: Slots(Dof.UN),
    },
    material_kinds=frozenset({"linear_elastic"}),
)


@pytest.fixture
def regs3(regs: Registries) -> Registries:
    for f in (LB_TRI3, LB_ONE, BUBBLE, SOLID):
        regs.formulations.register(f)
    return regs


@pytest.fixture(scope="module")
def box() -> Mesh:
    return build(
        shapes=[Box(origin=Vec3(0, 0, 0), dx=1.0, dy=1.0, dz=1.0, label="box")],
        settings=MeshSettings(0.6, order=2),
    )


def _plate(r1: ModelSpec, formulation: str, target: str = "domain") -> ModelSpec:
    return r1.with_(
        domains={"plate": Domain(target=target, formulation=formulation, material="m")},
        supports={},
        load_cases={},
        analyses={},
    )


def test_formulation_carrier_rules():
    with pytest.raises(SpecError, match="at least 2"):
        replace(
            LB_TRI3,
            dim=1,
            element_types=frozenset({ElementType.LINE2}),
            plane="any",
            dofs={Carrier.FACE: Slots(Dof.UX)},
        )
    with pytest.raises(SpecError, match="dim 2 formulation"):
        replace(SOLID, dofs={Carrier.EDGE: Slots(Dof.UN)})
    with pytest.raises(SpecError, match="XY plane"):
        replace(LB_TRI3, plane="any")
    with pytest.raises(SpecError, match="not tabulated"):
        replace(
            SOLID,
            element_types=frozenset({ElementType.HEX8}),
            dofs={Carrier.EDGE: Slots(Dof.UX)},
        )


def test_reference_edges_match_gmsh_midside_nodes(r3m: Mesh, box: Mesh):
    for mesh, element_type in ((r3m, ElementType.TRI6), (box, ElementType.TET10)):
        x = np.asarray(mesh.nodes.coords).reshape(-1, 3)
        conn = np.asarray(mesh.blocks_by_type()[element_type].connectivity)
        cell = reference_cell(element_type)
        assert cell.edges is not None
        for k, (a, b) in enumerate(cell.edges):
            mid = (x[conn[:, a]] + x[conn[:, b]]) / 2
            assert_allclose(x[conn[:, cell.vertices + k]], mid, atol=ATOL)


def test_planar_edges(r1: ModelSpec, r1m: Mesh, regs3: Registries):
    model = resolve(_plate(r1, PLATE.name), r1m, registries=regs3)
    top = model.topology
    tri = model.domain("plate").blocks[ElementType.TRI3]
    n_vertices = len(np.unique(tri.connectivity))
    assert len(top.edges) == n_vertices + tri.count - 1  # Euler, one simply connected region
    assert np.all(top.edges[:, 0] < top.edges[:, 1])
    assert top.n_cells == tri.count
    ents = top.elements[ElementType.TRI3]
    local = tri.connectivity[:, [[0, 1], [1, 2], [2, 0]]]
    assert_array_equal(np.sort(local, axis=2), top.edges[ents.edges[tri.rows]])
    assert_array_equal(local[:, :, 0] > local[:, :, 1], ents.edge_flips[tri.rows])
    uses = np.bincount(ents.edges[tri.rows].ravel())
    assert set(uses.tolist()) == {1, 2}
    axes = top.edge_axes(model.nodes)
    assert_allclose(np.einsum("ij,ij->i", axes[:, 0], axes[:, 1]), 0.0, atol=ATOL)
    assert_allclose(np.cross(axes[:, 0], axes[:, 1]), axes[:, 2], atol=ATOL)


def test_tet_faces_are_shared_with_opposite_orientation(box: Mesh, regs3: Registries):
    spec = ModelSpec(
        materials={"s": LinearElastic(E=1.0, nu=0.2)},
        domains={"box": Domain(target="box", formulation=SOLID.name, material="s")},
    )
    model = resolve(spec, box, registries=regs3)
    top = model.topology
    ents = top.elements[ElementType.TET10]
    rows = model.domain("box").blocks[ElementType.TET10].rows
    faces, flips = ents.faces[rows].ravel(), ents.face_flips[rows].ravel()
    uses = np.bincount(faces)
    assert set(uses.tolist()) == {1, 2}
    for face in np.flatnonzero(uses == 2)[:50]:
        assert sorted(flips[faces == face].tolist()) == [False, True]
    conn = model.domain("box").blocks[ElementType.TET10].connectivity
    x = model.nodes
    centroid = x[conn[:, :4]].mean(axis=1)
    normals = top.face_axes(x)[ents.faces[rows], 0]
    centres = x[top.faces[ents.faces[rows]]].mean(axis=2)
    outward = np.einsum("mfi,mfi->mf", normals, centres - centroid[:, None, :]) > 0
    assert_array_equal(outward, ~ents.face_flips[rows])
    layout = model.dof_layout
    assert list(layout.carriers) == [Carrier.VERTEX, Carrier.EDGE, Carrier.FACE]
    assert layout.size == 3 * box.num_nodes + len(top.faces)


def test_strict_lower_bound_edge_slots(r1: ModelSpec, r1m: Mesh, regs3: Registries):
    edge = Label("edge01", 1)
    spec = _plate(r1, LB_TRI3.name).with_(
        frames={"n": Normal(of=edge)},
        supports={"s": Support(target=edge, prescribed={"un": 0.5}, frame="n")},
    )
    model = resolve(spec, r1m, registries=regs3)
    top, layout = model.topology, model.dof_layout
    assert layout.size == 4 * len(top.edges)
    assert layout.dof(Carrier.EDGE, 0, "un", slot=1) == 2
    assert layout.dof(Carrier.EDGE, 1, "ut1", slot=0) == 5
    line = np.asarray(r1m.blocks_by_type()[ElementType.LINE2].connectivity)
    on_edge = top.lookup(
        Carrier.EDGE, line[r1m.element_indices_in_group("edge01", 1)[ElementType.LINE2]]
    )
    assert np.all(on_edge >= 0)
    expected = layout.dofs(Carrier.EDGE, on_edge, "un").ravel()
    order = np.argsort(expected)
    assert_array_equal(model.supports.prescribed, expected[order])
    frame_n = model.frames["n"].axes_at(top.edges[on_edge].ravel()).reshape(-1, 2, 3, 3)
    own_n = top.edge_axes(model.nodes)[on_edge, 0]
    sign = np.sign(np.einsum("mi,mi->m", frame_n[:, :, 0].mean(axis=1), own_n))
    assert_allclose(model.supports.prescribed_values, np.repeat(0.5 * sign, 2)[order], atol=ATOL)


def test_slot_counts_must_agree(r3m_halves: Mesh, regs3: Registries):
    regs3.formulations.register(
        replace(LB_TRI3, element_types=frozenset({ElementType.TRI6})), replace=True
    )
    regs3.formulations.register(
        replace(LB_ONE, element_types=frozenset({ElementType.TRI6})), replace=True
    )
    spec = ModelSpec(
        materials={"m": PlateYieldMoments(mpx=1.0, mpxn=1.0, mpy=1.0, mpyn=1.0)},
        domains={
            "a": Domain(target="left_half", formulation=LB_TRI3.name, material="m"),
            "b": Domain(target="right_half", formulation=LB_ONE.name, material="m"),
        },
    )
    issues = validate(spec, r3m_halves, registries=regs3).errors
    assert [(i.code, i.ref) for i in issues] == [("dof.count_conflict", ("domains", "b"))]


def test_cell_carrier(r1: ModelSpec, r1m: Mesh, regs3: Registries):
    model = resolve(_plate(r1, BUBBLE.name), r1m, registries=regs3)
    layout = model.dof_layout
    n_tri = model.topology.n_cells
    vertices = len(np.unique(model.domain("plate").blocks[ElementType.TRI3].connectivity))
    assert layout.size == vertices + 2 * n_tri
    first_cell = layout.dof(Carrier.CELL, 0, "uz")
    assert first_cell == vertices
    assert DISC.dofs[Carrier.EDGE].components == ("ux", "uy")


@pytest.mark.parametrize("scale", [1, 3_000_000])
def test_unique_rows_key_and_fallback_paths(scale: int):
    """Small rows use int64 keys; vertex rows too large for one key fall back to a row sort."""
    rows = np.array([[3, 5, 7], [0, 1, 2], [3, 5, 7], [0, 1, 4]], dtype=np.intp) * scale
    unique, inverse = _unique_rows(rows)
    assert_array_equal(unique, np.unique(rows, axis=0))
    assert_array_equal(unique[inverse], rows)


def test_unique_ids_keeps_missing_once():
    ids = np.array([4, -1, 2, 4, -1, 0], dtype=np.intp)
    assert_array_equal(_unique_ids(ids, 5), [-1, 0, 2, 4])


def _solid(target: Label, **support: object) -> ModelSpec:
    return ModelSpec(
        domains={"s": Domain(target="box", formulation="test.solid.tet10", material="m")},
        materials={"m": LinearElastic(E=1.0, nu=0.2)},
        supports={"s": Support(target=target, **support)},  # pyright: ignore[reportArgumentType]
    )


@pytest.fixture(scope="module")
def wedge() -> Mesh:
    """A wedge with its left side in x = 0 and one side that slopes, both with a name."""
    section = Polygon([Vec3(0, 0, 0), Vec3(2, 0, 0), Vec3(0, 1, 0)])
    left = Extrude(Line(Vec3(0, 0, 0), Vec3(0, 1, 0)), (0, 0, 1), label="left")
    slope = Extrude(Line(Vec3(2, 0, 0), Vec3(0, 1, 0)), (0, 0, 1), label="slope")
    return build(
        shapes=[Extrude(section, (0, 0, 1), label="box"), left, slope],
        settings=MeshSettings(0.8, order=2),
    )


def _faces(mesh: Mesh, regs: Registries, spec: ModelSpec) -> tuple[ResolvedModel, np.ndarray]:
    """The model, and the ``un`` of the faces of its support's target."""
    model = resolve(spec, mesh, registries=regs)
    rows = {t: table.rows for t, table in model.select(spec.supports["s"].target).items()}
    faces = model.topology.entities_in(Carrier.FACE, rows, model.index)
    return model, model.dof_layout.dofs(Carrier.FACE, faces, "un")[:, 0]


@pytest.mark.parametrize(
    ("side", "comps", "held"),
    [
        ("left", ("ux", "uy", "uz"), True),
        ("left", ("ux",), True),
        ("left", ("uy", "uz"), False),
        ("slope", ("ux", "uy", "uz"), True),
        ("slope", ("ux", "uy"), True),
        ("slope", ("ux",), False),
    ],
)
def test_global_support_holds_the_normals_along_it(
    wedge: Mesh, regs3: Registries, side: str, comps: tuple[str, ...], held: bool
):
    model, un = _faces(wedge, regs3, _solid(Label(side, 2), restrained=comps))
    assert (un >= 0).all()
    assert np.isin(un, model.supports.restrained).all() == held
    assert np.isin(un, model.supports.restrained).any() == held
    assert model.supports.projections == ()


@pytest.mark.parametrize("frame", [None, "turned"])
def test_support_on_a_surface_of_a_solid_holds_its_edges(
    wedge: Mesh, regs3: Registries, frame: str | None
):
    # The triangles of the surface are in no domain of their own.
    comp = "ux" if frame is None else "un"
    spec = _solid(Label("left", 2), restrained=(comp,), frame=frame)
    spec = spec.with_(frames={"turned": Basis(e1=(1.0, 0.0), e2=(0.0, 1.0))})
    model = resolve(spec, wedge, registries=regs3)
    x = np.asarray(model.nodes)
    edges = np.flatnonzero(np.isclose(x[model.topology.edges][:, :, 0], 0.0).all(axis=1))
    if frame is None:
        dofs = model.dof_layout.dofs(Carrier.EDGE, edges, "ux")[:, 0]
        assert np.isin(dofs, model.supports.restrained).all()
        assert model.supports.projections == ()
    else:
        held = [p.entities for p in model.supports.projections if p.carrier is Carrier.EDGE]
        assert np.isin(edges, np.concatenate(held)).all()


def test_prescribed_displacement_gives_the_normal_of_the_faces(wedge: Mesh, regs3: Registries):
    target = Label("slope", 2)
    spec = _solid(target, restrained=("uz",), prescribed={"ux": 0.3, "uy": -0.1})
    model, un = _faces(wedge, regs3, spec)
    values = dict(
        zip(model.supports.prescribed.tolist(), model.supports.prescribed_values, strict=True)
    )
    faces = model.dof_layout.carriers[Carrier.FACE].table[:, 0, 0]
    normals = model.topology.face_axes(model.nodes)[np.searchsorted(faces, un), 0]
    assert_allclose([values[d] for d in un.tolist()], normals @ [0.3, -0.1, 0.0], atol=ATOL)


def test_global_support_on_strict_edges(r1: ModelSpec, r1m: Mesh, regs3: Registries):
    # The layout has no ux uy at all: both follow from the axes of the edges.
    spec = _plate(r1, "test.disc.lb_tri3").with_(
        supports={"s": Support(target=Label("edge01", 1), restrained=("ux", "uy"))}
    )
    model = resolve(spec, r1m, registries=regs3)
    rows = {t: table.rows for t, table in model.select(Label("edge01", 1)).items()}
    edges = model.topology.entities_in(Carrier.EDGE, rows, model.index)
    dofs = [model.dof_layout.dofs(Carrier.EDGE, edges, c).ravel() for c in ("un", "ut1")]
    assert_array_equal(model.supports.restrained, np.sort(np.concatenate(dofs)))
