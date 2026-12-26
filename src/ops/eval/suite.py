"""Frozen local benchmark suite for PART_11."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

SUITE_VERSION = 1
CATEGORIES = ("bugfix", "feature", "refactor", "tests_docs", "web_ui", "data_devops")


@dataclass(frozen=True)
class TaskBlueprint:
    category: str
    slug: str
    difficulty: str
    prompt: str
    function: str
    reference: str
    cases: tuple[tuple[tuple[Any, ...], Any], ...]
    timeout_seconds: int

    @property
    def task_id(self) -> str:
        return f"{self.category}/{self.slug}"


def _bp(
    category: str,
    slug: str,
    difficulty: str,
    prompt: str,
    function: str,
    reference: str,
    cases: list[tuple[tuple[Any, ...], Any]],
    timeout_seconds: int,
) -> TaskBlueprint:
    return TaskBlueprint(
        category=category,
        slug=slug,
        difficulty=difficulty,
        prompt=prompt,
        function=function,
        reference=reference,
        cases=tuple(cases),
        timeout_seconds=timeout_seconds,
    )


BLUEPRINTS: tuple[TaskBlueprint, ...] = (
    _bp(
        "bugfix",
        "paginate",
        "easy",
        "Fix `paginate(items, page, size)` so page numbers start at 1 and never reuse or skip "
        "items.",
        "paginate",
        "def paginate(items, page, size):\n"
        "    start = (page - 1) * size\n"
        "    return list(items[start:start + size])\n",
        [(([1, 2, 3, 4, 5], 1, 2), [1, 2]), (([1, 2, 3, 4, 5], 2, 2), [3, 4])],
        20,
    ),
    _bp(
        "bugfix",
        "wrap_hour",
        "easy",
        "Fix `wrap_hour(hour)` so any integer maps to a valid 0-23 clock hour.",
        "wrap_hour",
        "def wrap_hour(hour):\n    return hour % 24\n",
        [((25,), 1), ((-1,), 23), ((24,), 0)],
        20,
    ),
    _bp(
        "bugfix",
        "valid_username",
        "medium",
        "Fix `valid_username(text)` to accept 3-16 lowercase letters, digits, or underscores.",
        "valid_username",
        "import re\n\n"
        "def valid_username(text):\n"
        "    return bool(re.fullmatch(r'[a-z0-9_]{3,16}', text))\n",
        [(("ada_1",), True), (("Ada",), False), (("ab",), False)],
        25,
    ),
    _bp(
        "bugfix",
        "parse_csv_line",
        "medium",
        "Fix `parse_csv_line(line)` for quoted commas and doubled quotes.",
        "parse_csv_line",
        "def parse_csv_line(line):\n"
        "    rows = []\n"
        "    current = []\n"
        "    value = []\n"
        "    quoted = False\n"
        "    index = 0\n"
        "    while index < len(line):\n"
        "        char = line[index]\n"
        "        if char == '\"' and quoted and index + 1 < len(line) "
        "and line[index + 1] == '\"':\n"
        "            value.append('\"')\n"
        "            index += 2\n"
        "            continue\n"
        "        if char == '\"':\n"
        "            quoted = not quoted\n"
        "        elif char == ',' and not quoted:\n"
        "            current.append(''.join(value))\n"
        "            value = []\n"
        "        else:\n"
        "            value.append(char)\n"
        "        index += 1\n"
        "    current.append(''.join(value))\n"
        "    rows.append(current)\n"
        "    return rows[0]\n",
        [(('a,"b,c",d',), ["a", "b,c", "d"]), (('"a""b",c',), ['a"b', "c"])],
        35,
    ),
    _bp(
        "bugfix",
        "dedupe_events",
        "medium",
        "Fix `dedupe_events(events)` to keep the last event for each id and preserve last-seen "
        "order.",
        "dedupe_events",
        "def dedupe_events(events):\n"
        "    latest = {}\n"
        "    for event in events:\n"
        "        latest.pop(event['id'], None)\n"
        "        latest[event['id']] = event\n"
        "    return list(latest.values())\n",
        [
            (
                ([{"id": 1, "v": "a"}, {"id": 2, "v": "b"}, {"id": 1, "v": "c"}],),
                [{"id": 2, "v": "b"}, {"id": 1, "v": "c"}],
            ),
        ],
        30,
    ),
    _bp(
        "feature",
        "chunk_items",
        "easy",
        "Implement `chunk_items(items, size)` returning a list of lists with a final short chunk.",
        "chunk_items",
        "def chunk_items(items, size):\n"
        "    return [list(items[index:index + size]) for index in range(0, len(items), size)]\n",
        [(([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]]), (([], 3), [])],
        20,
    ),
    _bp(
        "feature",
        "moving_average",
        "medium",
        "Implement `moving_average(values, width)` using only full windows and rounded 4 decimals.",
        "moving_average",
        "def moving_average(values, width):\n"
        "    if width < 1:\n"
        "        raise ValueError('width must be positive')\n"
        "    return [round(sum(values[i:i + width]) / width, 4) "
        "for i in range(len(values) - width + 1)]\n",
        [(([1, 2, 3, 4], 2), [1.5, 2.5, 3.5]), (([1, 2], 3), [])],
        25,
    ),
    _bp(
        "feature",
        "parse_duration",
        "medium",
        "Implement `parse_duration(text)` for `s`, `m`, and `h` suffixes and return total seconds.",
        "parse_duration",
        "def parse_duration(text):\n"
        "    units = {'s': 1, 'm': 60, 'h': 3600}\n"
        "    return int(text[:-1]) * units[text[-1]]\n",
        [(("45m",), 2700), (("2h",), 7200), (("30s",), 30)],
        25,
    ),
    _bp(
        "feature",
        "format_bytes",
        "easy",
        "Implement `format_bytes(count)` using B, KiB, MiB, GiB with one decimal above bytes.",
        "format_bytes",
        "def format_bytes(count):\n"
        "    if count < 1024:\n"
        "        return f'{count} B'\n"
        "    for suffix, scale in (('GiB', 1024 ** 3), ('MiB', 1024 ** 2), ('KiB', 1024)):\n"
        "        if count >= scale:\n"
        "            return f'{count / scale:.1f} {suffix}'\n",
        [((512,), "512 B"), ((1536,), "1.5 KiB"), ((1048576,), "1.0 MiB")],
        20,
    ),
    _bp(
        "feature",
        "top_k",
        "medium",
        "Implement `top_k(items, key, k)` returning the k highest items, stable on ties.",
        "top_k",
        "def top_k(items, key, k):\n    return sorted(items, key=key, reverse=True)[:max(0, k)]\n",
        [(([3, 1, 4, 1, 5], None, 3), [5, 4, 3]), (([3, 1, 4, 1, 5], None, 0), [])],
        25,
    ),
    _bp(
        "refactor",
        "flatten_once",
        "easy",
        "Refactor `flatten_once(items)` to flatten one nesting level without recursion.",
        "flatten_once",
        "def flatten_once(items):\n"
        "    result = []\n"
        "    for item in items:\n"
        "        result.extend(item if isinstance(item, list) else [item])\n"
        "    return result\n",
        [(([1, [2, 3], 4],), [1, 2, 3, 4]), (([[], [1]],), [1])],
        20,
    ),
    _bp(
        "refactor",
        "merge_intervals",
        "medium",
        "Refactor `merge_intervals(intervals)` to merge overlapping or touching inclusive ranges.",
        "merge_intervals",
        "def merge_intervals(intervals):\n"
        "    merged = []\n"
        "    for start, end in sorted(intervals):\n"
        "        if merged and start <= merged[-1][1] + 1:\n"
        "            merged[-1] = [merged[-1][0], max(merged[-1][1], end)]\n"
        "        else:\n"
        "            merged.append([start, end])\n"
        "    return merged\n",
        [(([[1, 3], [2, 5], [8, 9]],), [[1, 5], [8, 9]]), (([[5, 5]],), [[5, 5]])],
        30,
    ),
    _bp(
        "refactor",
        "group_by_parity",
        "easy",
        "Refactor `group_by_parity(values)` into a dict with `even` and `odd` lists.",
        "group_by_parity",
        "def group_by_parity(values):\n"
        "    result = {'even': [], 'odd': []}\n"
        "    for value in values:\n"
        "        result['even' if value % 2 == 0 else 'odd'].append(value)\n"
        "    return result\n",
        [(([1, 2, 3],), {"even": [2], "odd": [1, 3]}), (([],), {"even": [], "odd": []})],
        20,
    ),
    _bp(
        "refactor",
        "binary_search",
        "medium",
        "Refactor `binary_search(values, target)` to return the index or -1 in a sorted list.",
        "binary_search",
        "def binary_search(values, target):\n"
        "    low, high = 0, len(values) - 1\n"
        "    while low <= high:\n"
        "        mid = (low + high) // 2\n"
        "        if values[mid] == target:\n"
        "            return mid\n"
        "        if values[mid] < target:\n"
        "            low = mid + 1\n"
        "        else:\n"
        "            high = mid - 1\n"
        "    return -1\n",
        [(([1, 3, 5, 7], 5), 2), (([1, 3, 5, 7], 2), -1)],
        30,
    ),
    _bp(
        "refactor",
        "rotate_left",
        "easy",
        "Refactor `rotate_left(values, count)` to rotate without mutating the input.",
        "rotate_left",
        "def rotate_left(values, count):\n"
        "    if not values:\n"
        "        return []\n"
        "    offset = count % len(values)\n"
        "    return list(values[offset:]) + list(values[:offset])\n",
        [(([1, 2, 3, 4], 1), [2, 3, 4, 1]), (([1, 2, 3], 4), [2, 3, 1])],
        20,
    ),
    _bp(
        "tests_docs",
        "is_palindrome",
        "easy",
        "Implement `is_palindrome(text)` ignoring case and non-alphanumeric characters.",
        "is_palindrome",
        "def is_palindrome(text):\n"
        "    cleaned = [char.lower() for char in text if char.isalnum()]\n"
        "    return cleaned == cleaned[::-1]\n",
        [(("A man, a plan, a canal: Panama",), True), (("ops",), False)],
        20,
    ),
    _bp(
        "tests_docs",
        "gcd",
        "easy",
        "Implement `gcd(a, b)` with the Euclidean algorithm for non-negative integers.",
        "gcd",
        "def gcd(a, b):\n    while b:\n        a, b = b, a % b\n    return a\n",
        [((12, 18), 6), ((0, 7), 7)],
        20,
    ),
    _bp(
        "tests_docs",
        "prime_factors",
        "medium",
        "Implement `prime_factors(number)` returning prime factors in ascending order.",
        "prime_factors",
        "def prime_factors(number):\n"
        "    factors = []\n"
        "    divisor = 2\n"
        "    while divisor * divisor <= number:\n"
        "        while number % divisor == 0:\n"
        "            factors.append(divisor)\n"
        "            number //= divisor\n"
        "        divisor += 1\n"
        "    if number > 1:\n"
        "        factors.append(number)\n"
        "    return factors\n",
        [((12,), [2, 2, 3]), ((13,), [13])],
        30,
    ),
    _bp(
        "tests_docs",
        "title_case",
        "easy",
        "Implement `title_case(text)` to uppercase each word's first letter and lowercase the "
        "rest.",
        "title_case",
        "def title_case(text):\n"
        "    return ' '.join(word[:1].upper() + word[1:].lower() for word in text.split(' '))\n",
        [(("hello WORLD",), "Hello World"), (("ops",), "Ops")],
        20,
    ),
    _bp(
        "tests_docs",
        "word_count",
        "easy",
        "Implement `word_count(text)` for case-insensitive words split on whitespace.",
        "word_count",
        "def word_count(text):\n"
        "    counts = {}\n"
        "    for word in text.lower().split():\n"
        "        counts[word] = counts.get(word, 0) + 1\n"
        "    return counts\n",
        [(("a A b",), {"a": 2, "b": 1}), (("",), {})],
        20,
    ),
    _bp(
        "web_ui",
        "escape_html",
        "easy",
        "Implement `escape_html(text)` for ampersand, angle brackets, and double quotes.",
        "escape_html",
        "def escape_html(text):\n"
        "    return str(text).replace('&', '&amp;').replace('<', '&lt;')"
        ".replace('>', '&gt;').replace('\"', '&quot;')\n",
        [(("<a&b>",), "&lt;a&amp;b&gt;"), (('"x"',), "&quot;x&quot;")],
        20,
    ),
    _bp(
        "web_ui",
        "parse_query",
        "medium",
        "Implement `parse_query(text)` returning a dict of decoded values and last-value wins.",
        "parse_query",
        "from urllib.parse import unquote_plus\n\n"
        "def parse_query(text):\n"
        "    result = {}\n"
        "    for part in text.lstrip('?').split('&'):\n"
        "        if not part:\n"
        "            continue\n"
        "        key, _, value = part.partition('=')\n"
        "        result[unquote_plus(key)] = unquote_plus(value)\n"
        "    return result\n",
        [(("a=1&b=hi+there",), {"a": "1", "b": "hi there"}), (("a=1&a=2",), {"a": "2"})],
        30,
    ),
    _bp(
        "web_ui",
        "build_query",
        "medium",
        "Implement `build_query(params)` with sorted keys and URL-safe quoting.",
        "build_query",
        "from urllib.parse import urlencode\n\n"
        "def build_query(params):\n"
        "    return urlencode(sorted(params.items()))\n",
        [(({"b": "x y", "a": "1"},), "a=1&b=x+y"), (({},), "")],
        25,
    ),
    _bp(
        "web_ui",
        "truncate_text",
        "easy",
        "Implement `truncate_text(text, limit)` using an ellipsis only when truncation occurs.",
        "truncate_text",
        "def truncate_text(text, limit):\n"
        "    if len(text) <= limit:\n"
        "        return text\n"
        "    return text[:max(0, limit - 1)] + '…'\n",
        [(("hello", 10), "hello"), (("hello", 4), "hel…")],
        20,
    ),
    _bp(
        "web_ui",
        "slugify",
        "medium",
        "Implement `slugify(text)` with lowercase ASCII words joined by hyphens.",
        "slugify",
        "import re\n\n"
        "def slugify(text):\n"
        "    words = re.findall(r'[a-z0-9]+', text.lower())\n"
        "    return '-'.join(words)\n",
        [(("Hello, Ops World!",), "hello-ops-world"), (("  -- ",), "")],
        25,
    ),
    _bp(
        "data_devops",
        "csv_escape",
        "easy",
        "Implement `csv_escape(value)` to quote fields containing comma, quote, newline, or CR.",
        "csv_escape",
        "def csv_escape(value):\n"
        "    text = str(value)\n"
        "    if any(char in text for char in ',\"\\n\\r'):\n"
        "        return '\"' + text.replace('\"', '\"\"') + '\"'\n"
        "    return text\n",
        [(("plain",), "plain"), (("a,b",), '"a,b"'), (('a"b',), '"a""b"')],
        20,
    ),
    _bp(
        "data_devops",
        "env_dict",
        "medium",
        "Implement `env_dict(lines)` ignoring blanks/comments and splitting on the first equals "
        "sign.",
        "env_dict",
        "def env_dict(lines):\n"
        "    if isinstance(lines, str):\n"
        "        lines = lines.splitlines()\n"
        "    result = {}\n"
        "    for line in lines:\n"
        "        stripped = line.strip()\n"
        "        if not stripped or stripped.startswith('#') or '=' not in stripped:\n"
        "            continue\n"
        "        key, value = stripped.split('=', 1)\n"
        "        result[key] = value\n"
        "    return result\n",
        [(("A=1\n# x\nB=two=2\n",), {"A": "1", "B": "two=2"})],
        25,
    ),
    _bp(
        "data_devops",
        "parse_semver",
        "medium",
        "Implement `parse_semver(text)` returning major, minor, and patch integers.",
        "parse_semver",
        "def parse_semver(text):\n"
        "    major, minor, patch = text.split('.')\n"
        "    return int(major), int(minor), int(patch)\n",
        [(("1.2.3",), (1, 2, 3)), (("0.1.0",), (0, 1, 0))],
        25,
    ),
    _bp(
        "data_devops",
        "bump_patch",
        "easy",
        "Implement `bump_patch(text)` to increase the patch version and drop any suffix.",
        "bump_patch",
        "def bump_patch(text):\n"
        "    core = text.split('-', 1)[0]\n"
        "    major, minor, patch = core.split('.')\n"
        "    return f'{int(major)}.{int(minor)}.{int(patch) + 1}'\n",
        [(("1.2.3",), "1.2.4"), (("2.0.9-beta",), "2.0.10")],
        20,
    ),
    _bp(
        "data_devops",
        "summarize_status",
        "medium",
        "Implement `summarize_status(codes)` returning total, ok, and failed counts.",
        "summarize_status",
        "def summarize_status(codes):\n"
        "    ok = sum(1 for code in codes if 200 <= code < 300)\n"
        "    return {'total': len(codes), 'ok': ok, 'failed': len(codes) - ok}\n",
        [
            (([200, 500, 204],), {"total": 3, "ok": 2, "failed": 1}),
            (([],), {"total": 0, "ok": 0, "failed": 0}),
        ],
        25,
    ),
)


def _starter(blueprint: TaskBlueprint) -> str:
    return (
        f"def {blueprint.function}(*args, **kwargs):\n"
        f"    raise NotImplementedError('implement {blueprint.function}')\n"
    )


def _hidden_test(blueprint: TaskBlueprint) -> str:
    lines = [
        "import importlib.util",
        "import os",
        "from pathlib import Path",
        "",
        "_DEFAULT = Path(__file__).resolve().parents[1] / 'starter' / 'solution.py'",
        "_PATH = Path(os.environ.get('OPS_SOLUTION_PATH', _DEFAULT))",
        "_SPEC = importlib.util.spec_from_file_location('candidate_solution', _PATH)",
        "assert _SPEC is not None and _SPEC.loader is not None",
        "_MODULE = importlib.util.module_from_spec(_SPEC)",
        "_SPEC.loader.exec_module(_MODULE)",
        "",
    ]
    for index, (args, expected) in enumerate(blueprint.cases, start=1):
        lines.extend(
            [
                f"def test_case_{index}():",
                f"    assert _MODULE.{blueprint.function}(*{args!r}) == {expected!r}",
                "",
            ]
        )
    return "\n".join(lines)


def _readme(blueprint: TaskBlueprint) -> str:
    return (
        f"# {blueprint.task_id}\n\n"
        f"Difficulty: {blueprint.difficulty}\n\n"
        f"Timeout: {blueprint.timeout_seconds} seconds\n\n"
        f"{blueprint.prompt}\n\n"
        "Write the implementation in `solution.py`. Hidden tests are not shown.\n"
    )


def write_suite(root: str | Path) -> Path:
    """Generate the deterministic task suite and return its manifest path."""
    target = Path(root)
    target.mkdir(parents=True, exist_ok=True)
    for blueprint in BLUEPRINTS:
        task_root = target / blueprint.category / blueprint.slug
        (task_root / "starter").mkdir(parents=True, exist_ok=True)
        (task_root / "reference").mkdir(parents=True, exist_ok=True)
        (task_root / "tests_hidden").mkdir(parents=True, exist_ok=True)
        (task_root / "README.md").write_text(_readme(blueprint), encoding="utf-8")
        (task_root / "starter" / "solution.py").write_text(_starter(blueprint), encoding="utf-8")
        (task_root / "reference" / "solution.py").write_text(blueprint.reference, encoding="utf-8")
        (task_root / "tests_hidden" / "test_solution.py").write_text(
            _hidden_test(blueprint), encoding="utf-8"
        )
        metadata = {
            "id": blueprint.task_id,
            "category": blueprint.category,
            "slug": blueprint.slug,
            "difficulty": blueprint.difficulty,
            "function": blueprint.function,
            "timeout_seconds": blueprint.timeout_seconds,
            "cases": len(blueprint.cases),
        }
        (task_root / "meta.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    manifest = {
        "schema": SUITE_VERSION,
        "task_count": len(BLUEPRINTS),
        "categories": list(CATEGORIES),
        "hash_algorithm": "sha256-path-bytes",
        "suite_hash": compute_suite_hash(target),
        "frozen": True,
        "source": "local-authoring",
    }
    path = target / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _task_files(root: Path) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if not path.is_file() or path.name == "manifest.json":
            continue
        if "__pycache__" in path.parts:
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def compute_suite_hash(root: str | Path) -> str:
    target = Path(root)
    digest = hashlib.sha256()
    for path in _task_files(target):
        digest.update(path.relative_to(target).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def load_manifest(root: str | Path) -> dict[str, Any]:
    path = Path(root) / "manifest.json"
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def verify_suite(root: str | Path) -> dict[str, Any]:
    target = Path(root)
    manifest = load_manifest(target)
    actual = compute_suite_hash(target)
    expected = str(manifest.get("suite_hash", ""))
    return {
        "valid": actual == expected and int(manifest.get("task_count", 0)) == len(BLUEPRINTS),
        "expected": expected,
        "actual": actual,
        "task_count": int(manifest.get("task_count", 0)),
    }


def blueprint_for(task_id: str) -> TaskBlueprint:
    for blueprint in BLUEPRINTS:
        if blueprint.task_id == task_id:
            return blueprint
    raise KeyError(f"unknown task: {task_id}")
