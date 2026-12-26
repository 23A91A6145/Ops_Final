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
    assert _MODULE.merge_intervals(*([[1, 3], [2, 5], [8, 9]],)) == [[1, 5], [8, 9]]

def test_case_2():
    assert _MODULE.merge_intervals(*([[5, 5]],)) == [[5, 5]]
