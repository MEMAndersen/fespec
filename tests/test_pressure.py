"""`Load.pressure`: element normals, sides, and what it refuses (docs/16-loads.md#pressure)."""

from collections.abc import Mapping

import numpy as np
import pytest
from numpy.testing import assert_allclose
from shapemesh import (
    Box,
    Circle,
    Disk,
    ElementType,
    Line,
    Mesh,
    MeshSettings,
    Polygon,
    Rectangle,
    Vec3,
    build,
)

from fespec import (
    AnyOf,
    Carrier,
    Dof,
    Domain,
    Formulation,
    Label,
    LinearAlongPath,
    Load,
    LoadCase,
    LoadComp,
    ModelSpec,
    Per,
    Registries,
    ResolvedModel,
    Slots,
    SpecError,
    resolve,
    validate,
)
from fespec.integrate import nodal_loads

from .conftest import DISC

ATOL = 1e-12
RTOL = 1e-12
# A quadratic edge is not quite a circle.
CIRCLE_ATOL = 5e-3

SOLID = Formulation(
    name="test.solid.tet4",
    dim=3,
    element_types=frozenset({ElementType.TET4}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY, Dof.UZ)},
    material_kinds=frozenset({"concrete"}),
)
SIDES = {
    "bottom": (Vec3(0, 0), Vec3(2, 0)),
    "right": (Vec3(2, 0), Vec3(2, 1)),
    "top": (Vec3(0, 1), Vec3(2, 1)),  # drawn the other way round
    "left": (Vec3(0, 1), Vec3(0, 0)),
}
HALVES = {"west": DISC, "east": DISC}


@pytest.fixture(scope="module")
def block() -> Mesh:
    """A 2 x 1 block of two halves, with its sides and the line between the halves."""
    return build(
        shapes=[
            Rectangle(origin=Vec3(0, 0), dx=1.0, dy=1.0, label="west"),
            Rectangle(origin=Vec3(1, 0), dx=1.0, dy=1.0, label="east"),
            *(Line(start=a, end=b, label=name) for name, (a, b) in SIDES.items()),
            Line(start=Vec3(1, 0), end=Vec3(1, 1), label="between"),
        ],
        settings=MeshSettings(0.4, order=2),
    )


def spec_with(r3: ModelSpec, load: Load, targets: Mapping[str, Formulation]) -> ModelSpec:
    domains = {
        name: Domain(
            target=name,
            formulation=formulation.name,
            material="C30",
            section="t200" if formulation is DISC else None,
        )
        for name, formulation in targets.items()
    }
    return r3.with_(
        domains=domains,
        overlays={},
        supports={},
        load_cases={"LC": LoadCase(scaled={"p": load})},
        combinations={},
        analyses={},
    )


def forces(model: ResolvedModel) -> tuple[np.ndarray, np.ndarray]:
    """Nodal forces ``(n, 3)`` and the points ``(n, 3)`` they act on, vertices then edges."""
    f = nodal_loads(model).scaled
    layout = model.dof_layout
    every = {
        Carrier.VERTEX: model.nodes,
        Carrier.EDGE: model.nodes[model.topology.edges].mean(axis=1),
    }
    parts: list[np.ndarray] = []
    for carrier, at in every.items():
        out = np.zeros((len(at), 3))
        for c, comp in enumerate((Dof.UX, Dof.UY, Dof.UZ)):
            dofs = layout.dofs(carrier, np.arange(len(at)), comp)[:, 0]
            out[dofs >= 0, c] = f[dofs[dofs >= 0]]
        parts.append(out)
    return np.concatenate(parts), np.concatenate(list(every.values()))


def test_one_pressure_goes_round_corners(r3: ModelSpec, block: Mesh, regs: Registries):
    target = AnyOf(*(Label(name, 1) for name in SIDES))
    model = resolve(spec_with(r3, Load.pressure(target, 3.0), HALVES), block, registries=regs)
    f, x = forces(model)
    assert_allclose(f.sum(axis=0), 0.0, atol=ATOL)
    assert_allclose(np.cross(x, f).sum(axis=0), 0.0, atol=ATOL)
    # The work in a uniform expansion is minus the pressure times twice the area.
    assert_allclose((f * x).sum(), -3.0 * 2.0 * 2.0, rtol=RTOL)


@pytest.mark.parametrize(
    ("side", "direction"),
    [("bottom", (0, 1)), ("right", (-1, 0)), ("top", (0, -1)), ("left", (1, 0))],
)
def test_it_pushes_into_the_material_however_the_line_is_drawn(
    r3: ModelSpec, block: Mesh, regs: Registries, side: str, direction: tuple[int, int]
):
    model = resolve(
        spec_with(r3, Load.pressure(Label(side, 1), 3.0), HALVES), block, registries=regs
    )
    (load,) = model.loading("LC").scaled
    axis = int(np.argmax(np.abs(direction)))
    # Only the component along the normal is left.
    assert load.components == ((LoadComp.FX, LoadComp.FY)[axis],)
    assert load.frame is None
    assert_allclose(load.values, 3.0 * direction[axis], rtol=RTOL)


@pytest.mark.parametrize(("into", "sign"), [("west", -1.0), ("east", 1.0)])
def test_between_two_domains_the_side_is_named(
    r3: ModelSpec, block: Mesh, regs: Registries, into: str, sign: float
):
    load = Load.pressure(Label("between", 1), 2.0, into=into)
    f, _ = forces(resolve(spec_with(r3, load, HALVES), block, registries=regs))
    assert_allclose(f.sum(axis=0), [2.0 * sign, 0.0, 0.0], atol=ATOL)


def test_pressure_that_grows_along_a_path(r3: ModelSpec, block: Mesh, regs: Registries):
    # Water against the right side: nothing at the top, 5 at the bottom.
    water = Load.pressure(
        Label("right", 1),
        0.0,
        distribution=LinearAlongPath(path_start=(2.0, 1.0), end={LoadComp.PRESSURE: 5.0}),
    )
    f, x = forces(resolve(spec_with(r3, water, HALVES), block, registries=regs))
    assert_allclose(f.sum(axis=0), [-2.5, 0.0, 0.0], atol=ATOL)
    assert_allclose((f[:, 0] * x[:, 1]).sum() / -2.5, 1.0 / 3.0, rtol=RTOL)


def test_curved_edges_use_the_normal_of_the_curve(r3: ModelSpec, regs: Registries):
    shapes = [
        Disk(center=Vec3(0, 0), radius=1.0, label="disk"),
        Circle(center=Vec3(0, 0), radius=1.0, label="rim"),
    ]
    mesh = build(shapes=shapes, settings=MeshSettings(0.5, order=2))
    load = Load.pressure(Label("rim", 1), 1.0)
    model = resolve(spec_with(r3, load, {"disk": DISC}), mesh, registries=regs)
    (resolved,) = model.loading("LC").scaled
    assert resolved.element_type is ElementType.LINE3
    assert resolved.components == (LoadComp.FX, LoadComp.FY)
    inward = -model.nodes[resolved.connectivity][:, :, :2]
    assert_allclose(resolved.values, inward, atol=CIRCLE_ATOL)
    f, _ = forces(model)
    assert_allclose(f.sum(axis=0), 0.0, atol=1e-6)


def test_pressure_on_two_faces_of_a_solid(r3: ModelSpec, regs: Registries):
    regs.formulations.register(SOLID)
    shapes = [
        Box(origin=Vec3(0, 0, 0), dx=1.0, dy=2.0, dz=3.0, label="box"),
        Polygon([(0, 0, 3), (1, 0, 3), (1, 2, 3), (0, 2, 3)], label="lid"),
        Polygon([(1, 0, 0), (1, 0, 3), (1, 2, 3), (1, 2, 0)], label="wall"),
    ]
    mesh = build(shapes=shapes, settings=MeshSettings(1.0))
    load = Load.pressure(Label("lid", 2) | Label("wall", 2), 2.0)
    f, _ = forces(resolve(spec_with(r3, load, {"box": SOLID}), mesh, registries=regs))
    assert_allclose(f.sum(axis=0), [-2.0 * 6.0, 0.0, -2.0 * 2.0], atol=ATOL)


def codes(spec: ModelSpec, mesh: Mesh, regs: Registries) -> list[tuple[str, object]]:
    return [(i.code, i.ref[-1]) for i in validate(spec, mesh, registries=regs).errors]


@pytest.mark.parametrize(
    ("load", "domains", "code"),
    [
        (Load.pressure(Label("between", 1), 1.0), HALVES, ("pressure.side", "target")),
        (Load.pressure(Label("left", 1), 1.0, into="east"), HALVES, ("pressure.side", "into")),
        (Load.pressure(Label("left", 1), 1.0), {"east": DISC}, ("pressure.side", "target")),
        (Load.pressure(Label("west", 2), 1.0), HALVES, ("pressure.side", "target")),
        (Load.pressure(Label("left", 1), 1.0, into="no"), HALVES, ("ref.dangling", "into")),
    ],
    ids=["both_sides", "wrong_domain", "no_domain", "its_own_area", "unknown"],
)
def test_a_pressure_needs_one_side(  # noqa: PLR0917
    r3: ModelSpec,
    block: Mesh,
    regs: Registries,
    load: Load,
    domains: dict[str, Formulation],
    code: tuple[str, str],
):
    found = codes(spec_with(r3, load, domains), block, regs)
    assert [c for c in found if c[0] != "domain.gap"] == [code]


def test_the_elements_must_carry_the_force(r1: ModelSpec, r1m: Mesh, regs: Registries):
    # In-plane pressure on the edge of a plate, which has no in-plane displacements.
    spec = r1.with_(
        load_cases={"LC1": LoadCase(scaled={"p": Load.pressure(Label("edge01", 1), 1.0)})}
    )
    assert codes(spec, r1m, regs) == [("load.component_missing", "components")]


@pytest.mark.parametrize(
    ("target", "components", "options", "match"),
    [
        (Label("top", 1), {"pressure": 1.0, "fx": 1.0}, {}, "of its own"),
        (Label("top", 1), {"pressure": 1.0}, {"frame": "n"}, "normal of each element"),
        (Label("p", 0), {"pressure": 1.0}, {}, "per length or per area"),
        (Label("top", 1), {"fx": 1.0}, {"into": "west"}, "only for a load"),
    ],
)
def test_what_a_pressure_cannot_have(
    target: Label, components: dict[str, float], options: dict[str, str], match: str
):
    with pytest.raises(SpecError, match=match):
        Load(
            target=target,
            components=components,
            frame=options.get("frame"),
            into=options.get("into"),
        )


def test_constructor_and_plain_target():
    load = Load.pressure("top", 1.5, per=Per.LENGTH)
    assert load == Load(target="top", per=Per.LENGTH, components={LoadComp.PRESSURE: 1.5})
