from dataclasses import replace

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from shapemesh import ElementType, Line, Mesh, MeshSettings, Point, Rectangle, Vec3, build

from fespec import (
    AnalysisKind,
    Carrier,
    Combination,
    Dof,
    Domain,
    Label,
    LinearAlongPath,
    Load,
    LoadCase,
    LoadComp,
    ModelSpec,
    Normal,
    Per,
    Registries,
    ResolvedModel,
    Slots,
    resolve,
    validate,
)
from fespec.integrate import load_vector, nodal_loads
from fespec.resolve.loads import accepted_nodes
from fespec.resolve.mesh_index import MeshIndex
from fespec.resolve.paths import PathError, resolve_path

from .conftest import DISC, PLATE, R1_HALF

RTOL = 1e-12
ATOL = 1e-12


def _sum(model: ResolvedModel, vector: np.ndarray, comp: str) -> float:
    total = 0.0
    for lay in model.dof_layout.carriers.values():
        col = lay.column(comp)
        if col >= 0:
            dofs = lay.table[:, :, col]
            total += float(vector[dofs[dofs >= 0]].sum())
    return total


def test_r1_pressure_total(r1: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r1, r1m, registries=regs)
    case = model.loading()
    assert case is model.load_cases["LC1"]
    (load,) = case.scaled
    assert load.element_type is ElementType.TRI3
    assert load.values.shape == (len(load.rows), 3, 1)
    assert load.components == ("fz",)
    assert load.per is Per.AREA
    assert_allclose(load.values, 2.0)
    loads = nodal_loads(model)
    assert_allclose(_sum(model, loads.scaled, "uz"), 2.0 * R1_HALF**2, rtol=RTOL)
    assert_allclose(loads.constant, 0.0)


def test_load_shares_mesh_table(r1: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r1, r1m, registries=regs)
    (load,) = model.loading().scaled
    table = model.index.tables[load.element_type]
    assert load.elements.source is table
    assert_array_equal(load.connectivity, table.connectivity[load.rows])
    # A constant load stores one row and broadcasts it over all elements and nodes.
    assert load.values.strides[:2] == (0, 0)
    assert not load.values.flags.writeable
    with pytest.raises(ValueError, match="read-only"):
        load.values[0, 0, 0] = 1.0


def test_r2_linear_line_load(r2: ModelSpec, r1m: Mesh, regs: Registries):
    model = resolve(r2, r1m, registries=regs)
    (load,) = model.loading("LC1").scaled
    x = model.nodes[load.connectivity][:, :, 0]
    # Starts at (0, h): value is x / h along edge12.
    assert_allclose(load.values[:, :, 0], x / R1_HALF, atol=ATOL)
    f = nodal_loads(model).scaled
    uz = model.dof_layout.dofs(Carrier.VERTEX, np.arange(len(model.nodes)), "uz")[:, 0]
    assert_allclose(f[uz].sum(), R1_HALF / 2, rtol=RTOL)
    # First moment about x = 0: integral of (x / h) x dx = h^2 / 3.
    assert_allclose((f[uz] * model.nodes[:, 0]).sum(), R1_HALF**2 / 3, rtol=1e-10)


def test_r3_line_load_and_combination(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    assert model.loading() is model.combinations["ULS"]
    (q,) = model.combinations["ULS"].scaled
    assert q.factor == 1.5
    assert q.case == "LC1"
    assert q.element_type is ElementType.LINE3
    assert_allclose(_sum(model, nodal_loads(model, "LC1").scaled, "uy"), -4.0, rtol=RTOL)
    assert_allclose(_sum(model, nodal_loads(model, "ULS").scaled, "uy"), -6.0, rtol=RTOL)


def test_tri6_area_load_total(r3: ModelSpec, r3m: Mesh, regs: Registries):
    body = Load(target="beam", per=Per.AREA, components={LoadComp.FX: 2.0})
    spec = r3.with_(load_cases={"LC1": LoadCase(constant={"body": body})})
    model = resolve(spec, r3m, registries=regs)
    f = nodal_loads(model, "LC1")
    assert_allclose(_sum(model, f.constant, "ux"), 2.0 * 8.0, rtol=RTOL)
    assert_allclose(f.scaled, 0.0)


def test_point_load(r1: ModelSpec, regs: Registries):
    mesh = build(
        shapes=[
            Rectangle(origin=Vec3(0, 0), dx=R1_HALF, dy=R1_HALF, label="domain"),
            Point(Vec3(1.0, 1.0), label="P"),
            *[Line(start=Vec3(*a), end=Vec3(*b), label=n) for n, a, b in _EDGES],
        ],
        settings=MeshSettings(0.5),
    )
    point = Load(target=Label("P", 0), components={LoadComp.FZ: 3.0})
    spec = r1.with_(load_cases={"LC1": LoadCase(scaled={"P": point})})
    model = resolve(spec, mesh, registries=regs)
    (load,) = model.loading("LC1").scaled
    assert load.element_type is ElementType.POINT1
    assert load.per is Per.POINT
    f = nodal_loads(model).scaled
    assert_allclose(_sum(model, f, "uz"), 3.0)
    node = int(load.connectivity[0, 0])
    assert_allclose(model.nodes[node], [1.0, 1.0, 0.0])


_EDGES = [
    ("edge01", (0, 0), (0, R1_HALF)),
    ("edge12", (0, R1_HALF), (R1_HALF, R1_HALF)),
    ("edge23", (R1_HALF, R1_HALF), (R1_HALF, 0)),
    ("edge30", (R1_HALF, 0), (0, 0)),
]


def test_local_frame_load(r3: ModelSpec, r3m: Mesh, regs: Registries):
    top = Label("top_edge", 1)
    pressure = Load(target=top, components={LoadComp.FN: 1.0}, frame="n")
    spec = r3.with_(
        frames={"n": Normal(of=top)}, load_cases={"LC1": LoadCase(scaled={"p": pressure})}
    )
    model = resolve(spec, r3m, registries=regs)
    f = nodal_loads(model, "LC1").scaled
    normal = model.frames["n"].axes_at(
        np.array([model.loading("LC1").scaled[0].connectivity[0, 0]])
    )[0, 0]
    total_y = _sum(model, f, "uy")
    assert_allclose(abs(total_y), 4.0, rtol=RTOL)
    assert_allclose(np.sign(total_y), np.sign(normal[1]))
    assert_allclose(_sum(model, f, "ux"), 0.0, atol=1e-12)


def test_load_component_missing(r3: ModelSpec, r3m_halves: Mesh, regs: Registries):
    plate6 = replace(
        DISC,
        name="test.plate.tri6",
        dofs={
            Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY),
            Carrier.EDGE: Slots(Dof.UZ, Dof.RX, Dof.RY),
        },
        load_components=(),
    )
    regs.formulations.register(plate6)
    names = frozenset({DISC.name, plate6.name})
    regs.analyses.register(AnalysisKind(name="test.fela", formulations=names), replace=True)
    left = Domain(target="left_half", formulation=DISC.name, material="C30", section="t200")
    right = Domain(target="right_half", formulation=plate6.name, material="C30", section="t200")
    load = Load(target=Label("top_edge", 1), components={LoadComp.FZ: 1.0})
    spec = r3.with_(
        domains={"left": left, "right": right},
        overlays={},
        load_cases={"LC1": LoadCase(scaled={"q": load})},
    )
    issues = validate(spec, r3m_halves, registries=regs).errors
    assert [(i.code, i.ref) for i in issues] == [
        ("load.component_missing", ("load_cases", "LC1", "scaled", "q", "components"))
    ]
    assert issues[0].tags


def test_path_errors_become_issues(r2: ModelSpec, r1m: Mesh, regs: Registries):
    bad = Load(
        target=Label("edge12", 1),
        components={LoadComp.FZ: 0.0},
        distribution=LinearAlongPath(path_start=(1.0, 1.0), end={LoadComp.FZ: 1.0}),
    )
    spec = r2.with_(load_cases={"LC1": LoadCase(scaled={"line": bad})})
    issues = validate(spec, r1m, registries=regs).errors
    assert [(i.code, i.ref) for i in issues] == [
        ("path.start", ("load_cases", "LC1", "scaled", "line", "distribution"))
    ]
    closed = Load(
        target=Label("edge01", 1) | Label("edge12", 1) | Label("edge23", 1) | Label("edge30", 1),
        components={LoadComp.FZ: 0.0},
        distribution=LinearAlongPath(path_start=(0.0, 0.0), end={LoadComp.FZ: 1.0}),
    )
    spec = r2.with_(load_cases={"LC1": LoadCase(scaled={"line": closed})})
    assert [i.code for i in validate(spec, r1m, registries=regs).errors] == ["path.closed"]


NODES = np.array([[0.0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [1, 1, 0]])


@pytest.mark.parametrize(
    ("conn", "start", "code"),
    [
        (np.empty((0, 2), dtype=np.intp), (0.0, 0.0, 0.0), "path.empty"),
        (np.array([[0, 1], [1, 2], [1, 4]]), (0.0, 0.0), "path.branched"),
        (np.array([[0, 1], [2, 3]]), (0.0, 0.0), "path.disconnected"),
        (np.array([[0, 0]]), (0.0, 0.0), "path.degenerate"),
        (np.array([[0, 1], [1, 2]]), (5.0, 0.0, 0.0), "path.start"),
    ],
)
def test_path_errors(conn: np.ndarray, start: tuple[float, ...], code: str):
    with pytest.raises(PathError) as info:
        resolve_path(NODES, conn.astype(np.intp), start)
    assert info.value.code == code


def test_path_ignores_order_and_orientation():
    path = resolve_path(NODES, np.array([[2, 1], [3, 2], [0, 1]], dtype=np.intp), (3.0, 0.0, 0.0))
    assert_array_equal(path.order, [1, 0, 2])
    assert_array_equal(path.reversed, [False, False, True])
    assert_allclose(path.corner_s, [0.0, 1.0, 2.0, 3.0])
    assert path.length == 3.0


def test_combination_skips_unknown_and_loading_defaults(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.with_(
        combinations={
            "A": Combination(factors={"LC1": 1.0}),
            "B": Combination(factors={"LC1": 2.0}),
        },
        analyses={},
    )
    model = resolve(spec, r3m, registries=regs)
    with pytest.raises(KeyError):
        model.loading()
    with pytest.raises(KeyError):
        model.loading("nope")
    assert model.loading("B").scaled[0].factor == 2.0


def test_accepted_nodes_per_measure(r1: ModelSpec, r1m: Mesh, regs: Registries):
    plate = replace(PLATE, load_components_by_per={Per.AREA: ("fz",)})
    regs.formulations.register(plate, replace=True)
    model = resolve(r1, r1m, registries=regs)
    found = accepted_nodes(MeshIndex(r1m), model.domains)
    n_nodes = int(r1m.nodes.tags.shape[0])
    assert (Per.AREA, "mx") not in found
    assert_array_equal(found[Per.AREA, "fz"], np.arange(n_nodes))
    assert_array_equal(found[Per.LENGTH, "mx"], np.arange(n_nodes))


def test_load_vector_of_a_subset(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    case = model.loading()
    full = nodal_loads(model)
    parts = [load_vector(model, [load]) for load in case.scaled]
    assert_allclose(sum(parts), full.scaled, atol=ATOL)
    assert_allclose(load_vector(model, []), 0.0)
