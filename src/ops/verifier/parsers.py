from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERNS = {
    "failed": re.compile(r"(\d+)\s+(?:failed|failures?|errors?)", re.I),
    "passed": re.compile(r"(\d+)\s+passed", re.I),
    "total": re.compile(r"(\d+)\s+total", re.I),
    "ruff": re.compile(r"Found\s+(\d+)\s+errors?", re.I),
    "eslint": re.compile(r"(\d+)\s+errors?", re.I),
    "tsc": re.compile(r"error\s+TS\d+", re.I),
}


@dataclass(frozen=True)
class ParserResult:
    passed: bool
    failed: int
    errors: tuple[str, ...]
    summary: str

    def as_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "errors": list(self.errors),
            "summary": self.summary,
        }


def _first(pattern: re.Pattern[str], text: str, default: int = 0) -> int:
    match = pattern.search(text)
    return int(match.group(1)) if match else default


def parse_pytest(output: str, exit_code: int) -> ParserResult:
    failed = _first(re.compile(r"(\d+)\s+failed", re.I), output)
    errors = _first(re.compile(r"(\d+)\s+errors?", re.I), output)
    passed = _first(_PATTERNS["passed"], output)
    ok = exit_code == 0 and failed == 0 and errors == 0
    summary = (
        "pytest: passed"
        if ok and passed == 0
        else f"pytest: {passed} passed, {failed} failed, {errors} errors"
    )
    diagnostics = tuple(line.strip()[:200] for line in output.splitlines() if "FAILED " in line)[
        :10
    ]
    return ParserResult(ok, failed + errors, diagnostics, summary)


def parse_jest(output: str, exit_code: int) -> ParserResult:
    failed = _first(re.compile(r"Tests:\s*(\d+)\s+failed", re.I), output)
    if not failed:
        failed = _first(re.compile(r"(\d+)\s+failed", re.I), output)
    total = _first(_PATTERNS["total"], output)
    passed = _first(_PATTERNS["passed"], output)
    ok = exit_code == 0 and failed == 0
    return ParserResult(
        ok, failed, (), f"jest: {passed} passed, {failed} failed of {total or passed + failed}"
    )


def parse_ruff(output: str, exit_code: int) -> ParserResult:
    count = _first(_PATTERNS["ruff"], output)
    if count == 0 and exit_code != 0 and output.strip():
        count = max(1, len([line for line in output.splitlines() if line.strip()]))
    return ParserResult(exit_code == 0 and count == 0, count, (), f"ruff: {count} error(s)")


def parse_eslint(output: str, exit_code: int) -> ParserResult:
    match = re.search(r"(\d+)\s+errors?,\s*(\d+)\s+warnings?", output, re.I)
    count = int(match.group(1)) if match else _first(_PATTERNS["eslint"], output)
    if count == 0 and exit_code not in (0,) and output.strip():
        count = 1
    return ParserResult(exit_code == 0 and count == 0, count, (), f"eslint: {count} error(s)")


def parse_tsc(output: str, exit_code: int) -> ParserResult:
    count = len(_PATTERNS["tsc"].findall(output))
    if count == 0 and exit_code != 0:
        count = 1
    return ParserResult(exit_code == 0 and count == 0, count, (), f"tsc: {count} error(s)")


def parse_generic(output: str, exit_code: int) -> ParserResult:
    failed = _first(_PATTERNS["failed"], output)
    if failed == 0 and exit_code != 0:
        failed = 1
    return ParserResult(exit_code == 0 and failed == 0, failed, (), f"check: {failed} failure(s)")


def parse_output(check: str, output: str, exit_code: int) -> ParserResult:
    parsers = {
        "pytest": parse_pytest,
        "jest": parse_jest,
        "ruff": parse_ruff,
        "eslint": parse_eslint,
        "tsc": parse_tsc,
    }
    if check in {"test", "pytest"}:
        if "jest" in output.lower() or "Tests:" in output:
            return parse_jest(output, exit_code)
        return parse_pytest(output, exit_code)
    if check in {"lint", "ruff"}:
        if "problems (" in output and "warnings" in output.lower():
            return parse_eslint(output, exit_code)
        return parse_ruff(output, exit_code)
    if check == "eslint":
        return parse_eslint(output, exit_code)
    if check in {"build", "tsc", "types", "typecheck"}:
        return parse_tsc(output, exit_code)
    parser = parsers.get(check)
    return parser(output, exit_code) if parser else parse_generic(output, exit_code)
