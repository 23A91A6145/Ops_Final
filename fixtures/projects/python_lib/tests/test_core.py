from demo_lib.core import retry


def test_retry_returns_one() -> None:
    assert retry() == 1
