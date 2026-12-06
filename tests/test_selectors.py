import pytest

from fespec import Difference, Intersection, Label, SpecError, Union


def test_label_is_positional_and_hashable():
    web = Label("web", 2)
    assert web == Label(name="web", dim=2)
    assert hash(web) == hash(Label("web", 2))
    assert web != Label("web", 1)
    assert len({web, Label("web", 2), Label("web", 1)}) == 2
    assert str(web) == "web@2"


@pytest.mark.parametrize("dim", [-1, 4, 2.0, True, "2"])
def test_label_rejects_bad_dim(dim: object):
    with pytest.raises(SpecError, match=r"Label\.dim"):
        Label("web", dim)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("name", ["", "  ", " web", "we'b", 'we"b', "a\nb"])
def test_label_rejects_bad_name(name: str):
    with pytest.raises(SpecError, match=r"Label\.name"):
        Label(name, 2)


def test_label_is_frozen():
    web = Label("web", 2)
    with pytest.raises(AttributeError):
        web.dim = 1  # pyright: ignore[reportAttributeAccessIssue]


def test_operators_build_set_operations():
    a, b, c = Label("a", 2), Label("b", 2), Label("c", 2)
    assert a | b == Union(a, b)
    assert a & b == Intersection(a, b)
    assert a - b == Difference(a, b)
    assert a | b | c == Union(a, b, c)
    assert a & b & c == Intersection(a, b, c)
    assert (a | b) - c == Difference(Union(a, b), c)


def test_equality_is_structural_and_order_sensitive():
    a, b = Label("a", 2), Label("b", 2)
    assert Union(a, b) == Union(Label("a", 2), Label("b", 2))
    assert Union(a, b) != Union(b, a)
    assert Union(a, b) != Intersection(a, b)
    assert len({Union(a, b), Union(a, b), Difference(a, b)}) == 2


def test_dim_and_labels():
    a, b, c = Label("a", 1), Label("b", 1), Label("c", 1)
    sel = ((a | b) & c) - a
    assert sel.dim == 1
    assert sel.labels() == (a, b, c)


def test_set_operations_reject_mixed_dims():
    with pytest.raises(SpecError, match="share one dim"):
        _ = Label("a", 2) | Label("b", 1)
    with pytest.raises(SpecError, match="share one dim"):
        Difference(Label("a", 2), Label("b", 1))


def test_set_operations_need_two_selectors():
    with pytest.raises(SpecError, match="at least two"):
        Union(Label("a", 2))


def test_set_operations_reject_plain_strings_with_hint():
    with pytest.raises(SpecError, match=r'write Label\("name", dim\)'):
        Union(Label("a", 2), "b")  # pyright: ignore[reportArgumentType]
