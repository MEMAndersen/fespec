import numpy as np
import pytest
from shapemesh import ElementType

from fespec import Carrier, LoadComp, Registries, ResolvedModel, resolve
from fespec._repr import array_repr, value_repr
from fespec.constraints import kinematic_constraints
from fespec.integrate import nodal_loads

from .conftest import DISC, FELA, PLATE, r5_mesh, r5_spec

MAX_FIELD_REPR = 600
"""No resolved field other than the node arrays may print longer than this for R5."""


@pytest.fixture(scope="module")
def model() -> ResolvedModel:
    regs = Registries.with_builtins()
    regs.formulations.register(PLATE)
    regs.formulations.register(DISC)
    regs.analyses.register(FELA)
    return resolve(r5_spec(), r5_mesh(), registries=regs)


def test_array_repr():
    assert array_repr(np.zeros((72, 6), dtype=np.int64)) == "int64[72, 6]"
    assert array_repr(np.zeros(0)) == "float64[0]"


def test_value_repr_containers_and_enums():
    value = {ElementType.TRI6: np.ones((2, 3)), Carrier.EDGE: (LoadComp.FX,)}
    assert value_repr(value) == "{TRI6: float64[2, 3], 'edge': ('fx',)}"
    assert value_repr(("a",)) == "('a',)"
    assert value_repr(()) == "()"


def test_model_repr_is_a_summary(model: ResolvedModel):
    n_tri6 = model.domains[0].count
    text = repr(model)
    assert text == (
        f"ResolvedModel(nodes={len(model.nodes)}, elements={{TRI6: {n_tri6}}}, "
        f"domains={{'beam': {n_tri6}}}, overlays=('h_bars', 'v_bars'), couplings=('joint',), "
        f"dofs={model.dof_layout.size}, restrained={len(model.supports.restrained)}, "
        "prescribed=0, frames=(), load_cases=('LC1', 'LC2'), combinations=('ULS',), "
        "warnings=0)"
    )


def test_field_reprs_print_arrays_as_shapes(model: ResolvedModel):
    for name in ResolvedModel.__dataclass_fields__:
        if name in ("spec", "nodes", "node_tags"):
            continue
        text = repr(getattr(model, name))
        assert "array(" not in text, name
        assert len(text) < MAX_FIELD_REPR, name
    table = model.domains[0].blocks[ElementType.TRI6]
    assert repr(table) == f"ElementTable(TRI6, count={table.count})"
    assert f"edges=int64[{len(model.topology.edges)}, 2]" in repr(model.topology)
    assert "values=float64[" in repr(model.load_cases)
    assert "array(" not in repr(nodal_loads(model))
    assert "array(" not in repr(kinematic_constraints(model))
