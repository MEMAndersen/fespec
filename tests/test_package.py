import fespec


def test_package_has_version():
    assert isinstance(fespec.__version__, str)
