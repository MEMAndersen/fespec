import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pytest
from numpy.testing import assert_allclose

from fespec import (
    Analysis,
    Basis,
    Combination,
    Concrete,
    Constant,
    Domain,
    Label,
    LinearAlongPath,
    LinearElastic,
    Load,
    LoadCase,
    LoadComp,
    ModelSpec,
    MohrCoulomb,
    Per,
    Plate,
    PlateYieldMoments,
    SmearedReinforcement,
    SpecError,
    Steel,
    Support,
    Thickness,
)

WEB = Label("web", 2)
TOP = Label("top", 1)

ATOL = 1e-12


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: LinearElastic(E=0.0, nu=0.3), r"LinearElastic\.E"),
        (lambda: LinearElastic(E=1.0, nu=0.5), r"LinearElastic\.nu"),
        (lambda: LinearElastic(E=1.0, nu=0.2, density=-1.0), "density"),
        (lambda: PlateYieldMoments(mpx=-1.0, mpxn=1.0, mpy=1.0, mpyn=1.0), "mpx"),
        (lambda: Concrete(fc=math.nan), "fc"),
        (lambda: Concrete(fc=30.0, nu_eff=0.0), "nu_eff"),
        (lambda: Concrete(fc=30.0, k=0.0), r"Concrete\.k"),
        (lambda: Steel(fy=True), "fy"),
        (lambda: MohrCoulomb(c=-1.0, phi=0.5), r"MohrCoulomb\.c"),
        (lambda: MohrCoulomb(c=1.0, phi=math.pi / 2), "radians"),
        (lambda: MohrCoulomb(c=0.0, phi=0.0), "no strength"),
        (lambda: MohrCoulomb(c=1.0, phi=0.0, ft=-1.0), r"MohrCoulomb\.ft"),
        (lambda: Thickness(t=0.0), r"Thickness\.t"),
        (lambda: Plate(offset=math.inf), "offset"),
        (lambda: Domain(target="", formulation="f", material="m"), r"Domain\.target"),
        (lambda: Domain(target=WEB, formulation="f", material="m", options=[]), "mapping"),  # pyright: ignore[reportArgumentType]
        (lambda: SmearedReinforcement(target=WEB, material="s", rho=0.0), "rho"),
        (
            lambda: SmearedReinforcement(
                target=WEB, material="s", rho=0.01, angle=45.0, direction=(1.0, 0.0)
            ),
            "not both",
        ),
        (
            lambda: SmearedReinforcement(
                target=WEB, material="s", rho=0.01, direction=(0.0, 0.0, 0.0)
            ),
            "zero vector",
        ),
        (lambda: Basis(e1=(0.0, 0.0)), "zero vector"),
        (lambda: Basis(e1=(1.0, 0.0, 0.0), e2=(1.0, 0.0, 0.0)), "orthogonal"),
        (lambda: Basis(e1=(1.0,)), "2 or 3 numbers"),
        (lambda: Support(target="left", restrained=("ux",)), "selector"),  # pyright: ignore[reportArgumentType]
        (lambda: Support(target=TOP), "at least one"),
        (lambda: Support(target=TOP, restrained=("ux", "ux")), "duplicates"),
        (
            lambda: Support(target=TOP, restrained=("ux",), prescribed={"ux": 1.0}),
            "both restrained",
        ),
        (lambda: Support(target=TOP, prescribed={"uy": math.nan}), "finite"),
        (lambda: Support.symmetry(TOP, "q"), "normal"),  # pyright: ignore[reportArgumentType]
        (lambda: Load(target=TOP, components={}), "must not be empty"),
        (lambda: Load(target=TOP, components={"fy": 1.0}, per=Per.AREA), "dim 2 target"),
        (lambda: Load(target="top", components={"fy": 1.0}), "per is required"),
        (lambda: Load(target=TOP, components={"fy": 1.0}, per="line"), "Load.per"),  # pyright: ignore[reportArgumentType]
        (
            lambda: Load(
                target=WEB,
                components={"fz": 1.0},
                distribution=LinearAlongPath(path_start=(0, 0), end={}),
            ),
            "per='length'",
        ),
        (lambda: LoadCase(scaled={"a": 1.0}), "must be Load"),  # pyright: ignore[reportArgumentType]
        (lambda: Combination(factors={}), "must not be empty"),
        (lambda: Combination(factors={"LC1": math.inf}), "finite"),
        (lambda: Analysis(kind="", loading="LC1"), r"Analysis\.kind"),
        (lambda: ModelSpec(domains={"a": Thickness(t=1.0)}), "must be a Domain"),  # pyright: ignore[reportArgumentType]
    ],
)
def test_constructors_check_own_fields(make: Callable[[], object], match: str):
    with pytest.raises(SpecError, match=match):
        make()


def test_items_are_frozen_keyword_only_and_read_only():
    domain = Domain(target=WEB, formulation="f", material="m", options={"order": 2})
    with pytest.raises(AttributeError):
        domain.material = "x"  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(TypeError):
        domain.options["order"] = 3  # pyright: ignore[reportIndexIssue]
    with pytest.raises(TypeError):
        Thickness(0.2)  # pyright: ignore[reportCallIssue]
    assert domain == Domain(target=WEB, formulation="f", material="m", options={"order": 2})


def test_items_without_mappings_are_hashable():
    assert hash(Thickness(t=0.2)) == hash(Thickness(t=0.2))
    assert hash(Support(target=TOP, restrained=("uy",))) == hash(
        Support(target=TOP, restrained=("uy",))
    )


def test_load_infers_per_and_keeps_plain_target():
    assert Load(target=TOP, components={"fy": 1.0}).per is Per.LENGTH
    load = Load(target="top", per="length", components={LoadComp.FY: -1})  # pyright: ignore[reportArgumentType]
    assert load.target == "top"
    assert load.per is Per.LENGTH
    assert load.dim == 1
    assert load.components == {"fy": -1.0}
    assert isinstance(load.distribution, Constant)


def test_per_dims():
    assert [p.dim for p in Per] == [0, 1, 2, 3]
    assert Per.of_dim(2) is Per.AREA


def test_basis_defaults_and_e3():
    basis = Basis(e1=(0.0, 1.0))
    assert basis.e1 == (0.0, 1.0, 0.0)
    assert basis.e2 is None
    assert basis.axes == ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    assert basis.e3 == (0.0, 0.0, 1.0)


def test_basis_normalizes_and_from_angle():
    s = math.sqrt(0.5)
    basis = Basis(e1=(2.0, 2.0))
    assert_allclose(basis.e1, (s, s, 0.0), atol=ATOL)
    assert_allclose(Basis.from_angle(45.0).e1, basis.e1, atol=ATOL)
    full = Basis(e1=(0.0, 0.0, 3.0), e2=(2.0, 0.0, 0.0))
    assert_allclose(np.array(full.axes), [[0, 0, 1], [1, 0, 0], [0, 1, 0]], atol=ATOL)


def test_basis_normalizing_twice_changes_nothing():
    basis = Basis(e1=(1.0, 1.0, 0.0), e2=(-1.0, 1.0, 0.0))
    assert Basis(e1=basis.e1, e2=basis.e2) == basis


def test_support_presets():
    assert Support.symmetry(TOP, "x").restrained == ("ux", "ry", "rz")
    assert Support.pinned(TOP).restrained == ("ux", "uy", "uz")
    assert Support.clamped(TOP).restrained == ("ux", "uy", "uz", "rx", "ry", "rz")
    assert Support.clamped(TOP).skip_missing


def test_axis_of_smeared_reinforcement():
    def axis(**direction: Any) -> tuple[float, float, float]:
        return SmearedReinforcement(target=WEB, material="s", rho=0.01, **direction).axis

    assert_allclose(axis(), (1.0, 0.0, 0.0), atol=ATOL)
    assert_allclose(axis(angle=30.0), (math.sqrt(0.75), 0.5, 0.0), atol=ATOL)
    assert_allclose(axis(direction=(3.0, 4.0)), (0.6, 0.8, 0.0), atol=ATOL)
    assert_allclose(axis(direction=(0.0, -3.0, 4.0)), (0.0, -0.6, 0.8), atol=ATOL)


def test_load_case_loads_merges_roles():
    a = Load(target=TOP, components={"fy": 1.0})
    case = LoadCase(scaled={"a": a}, constant={"g": a})
    assert list(case.loads) == ["a", "g"]


def test_model_spec_edit_helpers(r3: ModelSpec):
    spec = r3.with_item("sections", "t300", Thickness(t=0.3))
    assert "t300" in spec.sections
    assert "t300" not in r3.sections
    assert "sym" not in spec.without_item("supports", "sym").supports
    assert spec.with_(description="x").description == "x"
    with pytest.raises(SpecError, match="no item"):
        spec.without_item("supports", "nope")
    with pytest.raises(SpecError, match="no fields"):
        spec.with_(bogus=1)
    with pytest.raises(SpecError, match="must be a Support"):
        spec.with_item("supports", "x", Thickness(t=1.0))


def test_model_spec_collections_are_read_only(r3: ModelSpec):
    with pytest.raises(TypeError):
        r3.domains["x"] = r3.domains["beam"]  # pyright: ignore[reportIndexIssue]
