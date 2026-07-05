import schemas


def test_package_importable() -> None:
    assert schemas.__version__ == "0.1.0"
