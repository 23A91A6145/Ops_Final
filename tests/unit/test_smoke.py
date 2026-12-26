from __future__ import annotations

import pytest

from ops import __version__
from ops.cli.main import build_parser


def test_version_constant() -> None:
    assert __version__.startswith("0.1")


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["--version"])
    assert exc_info.value.code == 0
    assert __version__ in capsys.readouterr().out
