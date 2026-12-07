import json

import pytest

from fespec import CONJUGATE, Carrier, Dof, LoadComp


def test_members_are_plain_strings():
    assert Dof.UX == "ux"
    assert isinstance(Dof.UX, str)
    assert str(LoadComp.FY) == "fy"
    assert f"{Carrier.EDGE}" == "edge"
    assert json.dumps({Dof.UZ: [LoadComp.FZ]}) == '{"uz": ["fz"]}'
    assert Dof("rx") is Dof.RX
    assert "ut1" in Dof
    assert "rn" not in Dof


def test_conjugate_pairs():
    assert CONJUGATE[Dof.UX] is LoadComp.FX
    assert CONJUGATE[Dof.RZ] is LoadComp.MZ
    assert CONJUGATE[Dof.UT2] is LoadComp.FT2
    assert list(CONJUGATE) == list(Dof)
    with pytest.raises(TypeError):
        CONJUGATE[Dof.UX] = LoadComp.FY  # pyright: ignore[reportIndexIssue]


def test_vocabulary_order_is_layout_order():
    assert [d.value for d in Dof] == ["ux", "uy", "uz", "rx", "ry", "rz", "un", "ut1", "ut2"]
    assert [c.value for c in Carrier] == ["vertex", "edge", "face", "cell"]
    assert [c.dim for c in Carrier] == [0, 1, 2, None]
