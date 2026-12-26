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
    assert _MODULE.top_k(*([3, 1, 4, 1, 5], None, 3)) == [5, 4, 3]

def test_case_2():
    assert _MODULE.top_k(*([3, 1, 4, 1, 5], None, 0)) == []
