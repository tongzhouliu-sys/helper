import prompts


def test_package_importable() -> None:
    assert prompts.__version__ == "0.1.0"
