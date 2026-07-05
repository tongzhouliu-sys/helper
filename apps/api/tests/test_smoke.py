import api


def test_package_importable() -> None:
    assert api.__version__ == "0.1.0"
