import worker


def test_package_importable() -> None:
    assert worker.__version__ == "0.1.0"
