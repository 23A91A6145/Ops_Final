import importlib.util
import os
from pathlib import Path

_DEFAULT = Path(__file__).resolve().parents[1] / 'starter' / 'solution.py'
_PATH = Path(os.environ.get('OPS_SOLUTION_PATH', _DEFAULT))
_SPEC = importlib.util.spec_from_file_location('candidate_solution', _PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

def test_case_1():
    assert _MODULE.format_bytes(*(512,)) == '512 B'

def test_case_2():
    assert _MODULE.format_bytes(*(1536,)) == '1.5 KiB'

def test_case_3():
    assert _MODULE.format_bytes(*(1048576,)) == '1.0 MiB'
