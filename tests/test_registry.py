from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from shapemesh import ElementType

from fespec import (
    Carrier,
    Dof,
    Formulation,
    LoadComp,
    Per,
    Registry,
    RegistryError,
    Slots,
    SpecError,
)
from fespec import formulations as global_formulations
from fespec.registry import element_dim


def _disc(name: str = "disc.tri6", /, **overrides: object) -> Formulation:
    args: dict[str, object] = {
        "name": name,
        "dim": 2,
        "element_types": frozenset({ElementType.TRI6}),
        "dofs": {Carrier.VERTEX: Slots(Dof.UX, Dof.UY)},
        "material_kinds": frozenset({"concrete"}),
        "section_kinds": frozenset({"thickness"}),
    } | overrides
    return Formulation(**args)  # pyright: ignore[reportArgumentType]


@pytest.fixture
def registry() -> Registry[Formulation]:
    return Registry("formulation", lambda f: f.name)


def test_register_and_get(registry: Registry[Formulation]):
    disc = registry.register(_disc())
    assert registry.get("disc.tri6") is disc
    assert "disc.tri6" in registry
    assert len(registry) == 1
    assert list(registry) == ["disc.tri6"]


def test_register_same_item_twice_is_a_no_op(registry: Registry[Formulation]):
    registry.register(_disc())
    registry.register(_disc())
    assert len(registry) == 1


def test_duplicate_name_is_an_error_unless_replace(registry: Registry[Formulation]):
    registry.register(_disc())
    other = _disc(dim=1, element_types=frozenset({ElementType.LINE3}))
    with pytest.raises(RegistryError, match=r"formulation 'disc.tri6' is already registered"):
        registry.register(other)
    registry.register(other, replace=True)
    assert registry.get("disc.tri6") is other


def test_unknown_name_lists_close_matches_and_known_names(registry: Registry[Formulation]):
    registry.register(_disc("disc.stress.tri6"))
    registry.register(_disc("plate.kirchhoff"))
    with pytest.raises(RegistryError) as info:
        registry.get("disc.stress.tri3")
    text = str(info.value)
    assert "unknown formulation 'disc.stress.tri3'" in text
    assert "did you mean 'disc.stress.tri6'?" in text
    assert "Known: disc.stress.tri6, plate.kirchhoff" in text


def test_unknown_name_in_empty_registry(registry: Registry[Formulation]):
    with pytest.raises(RegistryError, match="Nothing is registered"):
        registry.get("x")
    with pytest.raises(LookupError):
        registry.unregister("x")


def test_unregister(registry: Registry[Formulation]):
    registry.register(_disc())
    registry.unregister("disc.tri6")
    assert "disc.tri6" not in registry


@pytest.fixture
def clean_global() -> Iterator[None]:
    before = set(global_formulations.names())
    yield
    for name in set(global_formulations.names()) - before:
        global_formulations.unregister(name)


@pytest.mark.usefixtures("clean_global")
def test_global_formulation_registry():
    global_formulations.register(_disc("test.disc"))
    assert global_formulations.get("test.disc").dim == 2


def test_formulation_defaults_and_normalization():
    dofs = {"edge": Slots("un", count=2), "vertex": Slots(Dof.UX, Dof.UY, "pp")}
    f = _disc(dofs=dofs, plane="xy")
    assert list(f.dofs) == [Carrier.VERTEX, Carrier.EDGE]
    assert f.dofs[Carrier.VERTEX].components == ("ux", "uy", "pp")
    assert f.dofs[Carrier.EDGE].count == 2
    assert f.components == ("ux", "uy", "pp", "un")
    assert f.load_components == (LoadComp.FX, LoadComp.FY, LoadComp.FN)
    assert _disc().plane == "any"
    assert hash(f) == hash(_disc(dofs=dofs, plane="xy"))
    with pytest.raises(TypeError):
        f.dofs[Carrier.FACE] = Slots("uz")  # pyright: ignore[reportIndexIssue]


def test_slots():
    slots = Slots(Dof.UN, Dof.UT1, count=2)
    assert slots.components == ("un", "ut1")
    assert slots.size == 4
    assert Slots("ux") == Slots("ux", count=1)
    for args, kwargs, match in [
        ((), {}, "at least one"),
        (("ux", "ux"), {}, "duplicates"),
        (("",), {}, "non-empty"),
        (("ux",), {"count": 0}, "count"),
        (("ux",), {"count": True}, "count"),
    ]:
        with pytest.raises(SpecError, match=match):
            Slots(*args, **kwargs)


def test_formulation_explicit_load_components():
    f = _disc(load_components=(LoadComp.FX, "q"))
    assert f.load_components == ("fx", "q")


def test_formulation_load_components_by_per():
    plate = _disc(
        dofs={Carrier.VERTEX: Slots(Dof.UZ, Dof.RX, Dof.RY)},
        load_components_by_per={"area": (LoadComp.FZ,)},
    )
    assert plate.load_components == ("fz", "mx", "my")
    assert dict(plate.load_components_by_per) == {Per.AREA: ("fz",)}
    assert plate.accepted_loads(Per.AREA) == ("fz",)
    assert plate.accepted_loads(Per.LENGTH) == ("fz", "mx", "my")
    assert plate.accepted_loads(Per.POINT) == ("fz", "mx", "my")


def test_formulation_params_type():
    @dataclass(frozen=True)
    class Opts:
        order: int = 2

    assert _disc(params=Opts).params is Opts


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"dim": 0}, "dim must be 1, 2 or 3"),
        ({"dim": True}, "dim must be 1, 2 or 3"),
        ({"element_types": frozenset[ElementType]()}, "must not be empty"),
        ({"element_types": frozenset({ElementType.LINE2})}, r"\['LINE2'\] do not have dim 2"),
        ({"dofs": {"node": Slots("ux")}}, "keys must be carriers"),
        ({"dofs": {}}, "at least one carrier"),
        ({"dofs": {Carrier.VERTEX: ("ux",)}}, "must be Slots"),
        ({"dofs": {Carrier.FACE: Slots("un")}}, "need a dim 3"),
        ({"load_components": ("fx", "fx")}, "duplicates"),
        ({"material_kinds": frozenset({" c"})}, "whitespace"),
        ({"plane": "xz"}, "plane must be"),
        ({"load_components_by_per": {"surface": ("fx",)}}, "keys must be"),
        ({"load_components_by_per": {Per.AREA: ("fz",)}}, r"\['fz'\], which are not in"),
        ({"load_components_by_per": {Per.AREA: ("fx", "fx")}}, "duplicates"),
    ],
)
def test_formulation_rejects_bad_fields(overrides: dict[str, object], match: str):
    with pytest.raises(SpecError, match=match):
        _disc(**overrides)


def test_formulation_rejects_bad_name():
    with pytest.raises(SpecError, match=r"Formulation\.name"):
        _disc("")


def test_formulation_is_keyword_only():
    with pytest.raises(TypeError):
        Formulation("x", 2)  # pyright: ignore[reportCallIssue]


@pytest.mark.parametrize(
    ("element_type", "dim"),
    [
        (ElementType.POINT1, 0),
        (ElementType.LINE3, 1),
        (ElementType.TRI6, 2),
        (ElementType.QUAD9, 2),
        (ElementType.TET10, 3),
        (ElementType.HEX27, 3),
        (ElementType.PRISM6, 3),
        (ElementType.PYRAMID5, 3),
    ],
)
def test_element_dim(element_type: ElementType, dim: int):
    assert element_dim(element_type) == dim
