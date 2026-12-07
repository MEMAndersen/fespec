"""Shared fixtures: test-only formulations and the reference specs (docs/30-reference-cases.md).

The formulations here stand in for plato and ReCoDeAn, which register their own.
"""

import pytest
from shapemesh import ElementType

from fespec import Analysis as AnalysisItem
from fespec import (
    AnalysisKind,
    Carrier,
    Combination,
    Concrete,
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
    PlateYieldMoments,
    Registries,
    Slots,
    SmearedReinforcement,
    Steel,
    Support,
    Thickness,
)

PLATE = Formulation(
    name="test.plate.tri3",
    dim=2,
    element_types=frozenset({ElementType.TRI3}),
    dofs={Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY)},
    material_kinds=frozenset({"plate_yield_moments"}),
    plane="xy",
)
DISC = Formulation(
    name="test.disc.tri6",
    dim=2,
    element_types=frozenset({ElementType.TRI6}),
    dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY), Carrier.EDGE: Slots(Dof.UX, Dof.UY)},
    material_kinds=frozenset({"concrete"}),
    section_kinds=frozenset({"thickness"}),
    overlay_kinds=frozenset({"smeared_reinforcement"}),
    plane="xy",
)
FELA = AnalysisKind(name="test.fela", formulations=frozenset({PLATE.name, DISC.name}))

# R1: quarter of a simply supported square plate (plato example), L = 5.
R1_HALF = 2.5


@pytest.fixture
def regs() -> Registries:
    """Built-in item types plus the test formulations and analysis."""
    regs = Registries.with_builtins()
    regs.formulations.register(PLATE)
    regs.formulations.register(DISC)
    regs.analyses.register(FELA)
    return regs


def r1_spec() -> ModelSpec:
    """R1: simply supported quarter plate, uniform pressure, FELA."""
    return ModelSpec(
        materials={"m": PlateYieldMoments(mpx=10.0, mpxn=10.0, mpy=10.0, mpyn=10.0)},
        domains={"plate": Domain(target="domain", formulation=PLATE.name, material="m")},
        supports={
            "simple": Support(target=Label("edge01", 1) | Label("edge30", 1), restrained=(Dof.UZ,)),
            "sym_x": Support.symmetry(Label("edge23", 1), "x"),
            "sym_y": Support.symmetry(Label("edge12", 1), "y"),
        },
        load_cases={
            "LC1": LoadCase(
                scaled={"p": Load(target="domain", per=Per.AREA, components={LoadComp.FZ: 2.0})}
            )
        },
        analyses={"lb": AnalysisItem(kind=FELA.name, loading="LC1")},
    )


def r2_spec() -> ModelSpec:
    """R2: R1 with a linear line load along the top symmetry edge instead of pressure."""
    line = Load(
        target=Label("edge12", 1),
        components={LoadComp.FZ: 0.0},
        distribution=LinearAlongPath(path_start=(0.0, R1_HALF), end={LoadComp.FZ: 1.0}),
    )
    return r1_spec().with_(load_cases={"LC1": LoadCase(scaled={"line": line})})


def r3_spec() -> ModelSpec:
    """R3: RC deep beam, FELA, two smeared reinforcement layers (ReCoDeAn example)."""
    return ModelSpec(
        materials={"C30": Concrete(fc=30.0, nu_eff=0.6), "B500": Steel(fy=500.0, fyc=0.0)},
        sections={"t200": Thickness(t=0.2)},
        domains={
            "beam": Domain(target="beam", formulation=DISC.name, material="C30", section="t200")
        },
        overlays={
            "h_bars": SmearedReinforcement(target="beam", material="B500", rho=0.015, angle=0.0),
            "v_bars": SmearedReinforcement(target="beam", material="B500", rho=0.015, angle=90.0),
        },
        supports={
            "shear": Support(target=Label("shear_support", 1), restrained=(Dof.UY,)),
            "sym": Support.symmetry(Label("symm_support", 1), "x"),
        },
        load_cases={
            "LC1": LoadCase(
                scaled={"q": Load(target=Label("top_edge", 1), components={LoadComp.FY: -1.0})}
            )
        },
        combinations={"ULS": Combination(factors={"LC1": 1.5})},
        analyses={"lb": AnalysisItem(kind=FELA.name, loading="ULS")},
    )


@pytest.fixture
def r1() -> ModelSpec:
    """R1 spec."""
    return r1_spec()


@pytest.fixture
def r2() -> ModelSpec:
    """R2 spec."""
    return r2_spec()


@pytest.fixture
def r3() -> ModelSpec:
    """R3 spec."""
    return r3_spec()
