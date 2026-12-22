import json
from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal
from shapemesh import Mesh

from fespec import (
    Carrier,
    Coupling,
    Dof,
    KinematicCoupling,
    Label,
    LoadComp,
    ModelSpec,
    Registries,
    SpecError,
    resolve,
    validate,
)
from fespec.constraints import kinematic_constraints
from fespec.io import spec_from_dict, spec_to_dict
from fespec.node_dofs import NodeDofs

from .conftest import r5_mesh, r5_spec

ATOL = 1e-12


@pytest.fixture(scope="module")
def r5m() -> Mesh:
    return r5_mesh()


def _codes(spec: ModelSpec, mesh: Mesh | None, regs: Registries) -> set[str]:
    return {i.code for i in validate(spec, mesh, registries=regs).errors}


# -- spec items ---------------------------------------------------------------


def test_kinematic_coupling_checks_its_fields():
    with pytest.raises(SpecError, match="selector"):
        KinematicCoupling(target="edge", point="ref", components=("ux",))  # type: ignore[arg-type]
    with pytest.raises(SpecError, match="dim 0"):
        KinematicCoupling(target=Label("e", 1), point=Label("ref", 1), components=("ux",))
    with pytest.raises(SpecError, match="empty"):
        KinematicCoupling(target=Label("e", 1), point="ref", components=())


def test_couplings_round_trip(regs: Registries):
    spec = r5_spec()
    back = spec_from_dict(json.loads(json.dumps(spec_to_dict(spec))), registries=regs)
    assert back == spec
    doc = spec_to_dict(spec)
    assert doc["couplings"]["joint"]["kind"] == "kinematic"
    assert doc["couplings"]["joint"]["point"] == "ref"


# -- spec rules ---------------------------------------------------------------


def test_coupling_components_must_be_global(regs: Registries):
    local = KinematicCoupling(target=Label("symm_support", 1), point="ref", components=("un",))
    codes = _codes(r5_spec().with_item("couplings", "joint", local), None, regs)
    assert "component.unknown" in codes


def test_coupling_components_count_as_model_components(regs: Registries):
    # rz is in no formulation; the coupling point makes it valid for supports and loads.
    assert validate(r5_spec(), registries=regs).ok
    without = r5_spec().with_(couplings={})
    assert "component.unknown" in _codes(without, None, regs)


def test_unregistered_coupling_kind(regs: Registries):
    regs.couplings.unregister("kinematic")
    assert "kind.unregistered" in _codes(r5_spec(), None, regs)


# -- resolve (R5) -------------------------------------------------------------


def test_r5_point_node_gets_its_components(r5m: Mesh, regs: Registries):
    model = resolve(r5_spec(), r5m, registries=regs)
    (joint,) = model.kinematic_couplings
    point = joint.point
    assert_allclose(model.nodes[point], (5.0, 1.0, 0.0), atol=ATOL)
    assert_array_equal(joint.nodes, np.unique(r5m.node_indices_in_group("symm_support", 1)))
    assert point not in joint.nodes
    assert_allclose(joint.offsets, model.nodes[joint.nodes] - model.nodes[point], atol=ATOL)
    assert not joint.offsets.flags.writeable
    layout = model.dof_layout
    assert layout.components == ("ux", "uy", "rz")
    vertex = layout.carriers[Carrier.VERTEX]
    assert vertex.components == ("ux", "uy", "rz")
    assert (layout.dofs(Carrier.VERTEX, np.array([point]), Dof.RZ) >= 0).all()
    assert (layout.dofs(Carrier.VERTEX, joint.nodes, Dof.RZ) < 0).all()
    restrained = {layout.dof(Carrier.VERTEX, point, c) for c in ("ux", "uy", "rz")}
    assert restrained <= set(model.supports.restrained.tolist())


def test_r5_load_on_coupling_point(r5m: Mesh, regs: Registries):
    model = resolve(r5_spec(), r5m, registries=regs)
    (load,) = model.load_cases["LC2"].constant
    (joint,) = model.kinematic_couplings
    assert load.components == (LoadComp.FX, LoadComp.MZ)
    assert_array_equal(load.connectivity.ravel(), [joint.point])
    assert_allclose(load.values.reshape(-1), [1.0, 2.0], atol=ATOL)


def test_point_must_be_in_the_mesh(r3m: Mesh, regs: Registries):
    assert _codes(r5_spec(), r3m, regs) == {"label.missing"}


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tie(Coupling):
    kind: ClassVar[str] = "test.tie"
    source: str


def test_consumer_coupling_kinds_pass_through(r5m: Mesh, regs: Registries):
    regs.couplings.register(_Tie)
    spec = r5_spec().with_item("couplings", "tie", _Tie(source="beam"))
    model = resolve(spec, r5m, registries=regs)
    assert [c.name for c in model.couplings] == ["joint"]
    assert [w.code for w in model.report.warnings] == ["coupling.unresolved"]


# -- constraint rows ----------------------------------------------------------


def _rigid_motion(spec: ModelSpec, mesh: Mesh, regs: Registries, *, a: float, b: float, w: float):
    """Model, constraints and a DOF vector moving the point by (a, b, w) and nodes rigidly."""
    model = resolve(spec, mesh, registries=regs)
    (joint,) = model.kinematic_couplings
    dofs = NodeDofs(model)
    u = np.zeros(model.dof_layout.size)
    point = np.array([joint.point])
    u[dofs.dofs(point, Dof.UX)] = a
    u[dofs.dofs(point, Dof.UY)] = b
    if Dof.RZ in joint.components:
        u[dofs.dofs(point, Dof.RZ)] = w
    r = joint.offsets
    u[dofs.dofs(joint.nodes, Dof.UX)] = a - w * r[:, 1]
    u[dofs.dofs(joint.nodes, Dof.UY)] = b + w * r[:, 0]
    return model, kinematic_constraints(model), u


def test_rigid_motion_satisfies_the_constraints(r5m: Mesh, regs: Registries):
    model, c, u = _rigid_motion(r5_spec(), r5m, regs, a=0.3, b=-0.2, w=0.01)
    (joint,) = model.kinematic_couplings
    # Two rows (ux, uy) per target node; the disc nodes carry no rz.
    assert c.n_rows == 2 * len(joint.nodes)
    assert c.n_cols == model.dof_layout.size
    assert_array_equal(c.coupling, 0)
    assert_allclose(c.dense() @ u, 0.0, atol=ATOL)
    # A pure stretch of the target is not rigid.
    stretched = u.copy()
    stretched[NodeDofs(model).dofs(joint.nodes, Dof.UY)] *= 1.1
    assert np.abs(c.dense() @ stretched).max() > 1e-4


def test_translation_only_coupling_has_no_lever_terms(r5m: Mesh, regs: Registries):
    spec = r5_spec()
    only = KinematicCoupling(
        target=Label("symm_support", 1), point="ref", components=(Dof.UX, Dof.UY)
    )
    spec = spec.with_item("couplings", "joint", only).with_(
        supports={"shear": spec.supports["shear"]}, load_cases={"LC1": spec.load_cases["LC1"]}
    )
    model, c, u = _rigid_motion(spec, r5m, regs, a=0.3, b=-0.2, w=0.0)
    (joint,) = model.kinematic_couplings
    assert c.n_rows == 2 * len(joint.nodes)
    assert len(c.values) == 2 * c.n_rows  # +1 on the node, -1 on the point
    assert_allclose(c.dense() @ u, 0.0, atol=ATOL)
