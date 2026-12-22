"""Shared fixtures: test-only formulations and the reference specs (docs/30-reference-cases.md).

The formulations here stand in for plato and ReCoDeAn, which register their own.
"""

import pytest
from shapemesh import ElementType, Line, Mesh, MeshSettings, Point, Rectangle, Vec3, build

from fespec import Analysis as AnalysisItem
from fespec import (
    AnalysisKind,
    Bar,
    BarEnd,
    Bond,
    Carrier,
    Combination,
    Concrete,
    Dof,
    Domain,
    EmbeddedBar,
    Formulation,
    KinematicCoupling,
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


def r4_spec() -> ModelSpec:
    """R4: R3 plus a discrete bar along the bottom, with a bond strength."""
    r3 = r3_spec()
    return r3.with_(
        materials={**r3.materials, "ribbed": Bond(fb=3.0)},
        sections={**r3.sections, "2d20": Bar.round(0.02, count=2)},
        couplings={
            "tie": EmbeddedBar(
                points=((0.05, 0.13), (4.0, 0.13)),
                hosts=("beam",),
                material="B500",
                section="2d20",
                bond="ribbed",
                end=BarEnd.ANCHORED,
            )
        },
    )


def r5_spec() -> ModelSpec:
    """R5: R3 with its right edge tied to a coupling point that is supported and loaded."""
    r3 = r3_spec()
    point = Label("ref", 0)
    return r3.with_(
        couplings={
            "joint": KinematicCoupling(
                target=Label("symm_support", 1),
                point="ref",
                components=(Dof.UX, Dof.UY, Dof.RZ),
            )
        },
        supports={
            "shear": r3.supports["shear"],
            "ref": Support(target=point, restrained=(Dof.UX, Dof.UY, Dof.RZ)),
        },
        load_cases={
            **r3.load_cases,
            "LC2": LoadCase(
                constant={"m": Load(target=point, components={LoadComp.FX: 1.0, LoadComp.MZ: 2.0})}
            ),
        },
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


def r1_mesh(order: int = 1, z: float = 0.0) -> Mesh:
    """R1 geometry: quarter plate ``domain`` with edges ``edge01 edge12 edge23 edge30``."""
    h = R1_HALF
    p = [Vec3(0, 0, z), Vec3(0, h, z), Vec3(h, h, z), Vec3(h, 0, z)]
    shapes = [
        Rectangle(origin=p[0], dx=h, dy=h, label="domain"),
        Line(start=p[0], end=p[1], label="edge01"),
        Line(start=p[1], end=p[2], label="edge12"),
        Line(start=p[2], end=p[3], label="edge23"),
        Line(start=p[3], end=p[0], label="edge30"),
    ]
    return build(shapes=shapes, settings=MeshSettings(0.5, order=order))


def r3_mesh(*, halves: bool = False) -> Mesh:
    """R3 geometry: 4 x 2 deep beam with ``shear_support symm_support top_edge``.

    With ``halves``, two more labels ``left_half`` and ``right_half`` split the beam.
    """
    p = [Vec3(0, 0), Vec3(4, 0), Vec3(4, 2), Vec3(0, 2)]
    shapes = [
        Rectangle(origin=p[0], dx=4.0, dy=2.0, label="beam"),
        Line(start=p[0], end=p[3], label="shear_support"),
        Line(start=p[1], end=p[2], label="symm_support"),
        Line(start=p[3], end=p[2], label="top_edge"),
    ]
    if halves:
        shapes += [
            Rectangle(origin=p[0], dx=2.0, dy=2.0, label="left_half"),
            Rectangle(origin=Vec3(2, 0), dx=2.0, dy=2.0, label="right_half"),
        ]
    return build(shapes=shapes, settings=MeshSettings(0.5, order=2))


def r5_mesh() -> Mesh:
    """R3 geometry plus a coupling point ``ref`` right of the beam."""
    shapes = [
        Rectangle(origin=Vec3(0, 0), dx=4.0, dy=2.0, label="beam"),
        Line(start=Vec3(0, 0), end=Vec3(0, 2), label="shear_support"),
        Line(start=Vec3(4, 0), end=Vec3(4, 2), label="symm_support"),
        Line(start=Vec3(0, 2), end=Vec3(4, 2), label="top_edge"),
        Point(Vec3(5, 1), label="ref"),
    ]
    return build(shapes=shapes, settings=MeshSettings(0.5, order=2))


@pytest.fixture(scope="session")
def r1m() -> Mesh:
    """R1 mesh, TRI3."""
    return r1_mesh()


@pytest.fixture(scope="session")
def r3m() -> Mesh:
    """R3 mesh, TRI6."""
    return r3_mesh()


@pytest.fixture(scope="session")
def r3m_halves() -> Mesh:
    """R3 mesh with two extra half labels."""
    return r3_mesh(halves=True)
