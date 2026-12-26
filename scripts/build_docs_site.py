#!/usr/bin/env python3
"""Build the static docs and download site from Markdown with the standard library only."""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "build" / "docs-site"
REPO_URL = "https://github.com/ops-local/ops"

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_UL_RE = re.compile(r"^\s*[-*]\s+(.*)$")
_OL_RE = re.compile(r"^\s*\d+\.\s+(.*)$")
_HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_HREF_RE = re.compile(r'(?:href|src)="([^"]+)"')
_ASSET_SUFFIXES = {".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp"}


@dataclass(frozen=True)
class Page:
    slug: str
    title: str
    section: str
    source: Path | None = None


NAV: list[tuple[str, list[Page]]] = [
    (
        "Start",
        [
            Page("index", "Home", "Start", ROOT / "docs/guides/home.md"),
            Page("download", "Download", "Start"),
            Page("quickstart", "Quickstart", "Start", ROOT / "docs/guides/quickstart.md"),
            Page(
                "full-acceptance",
                "Full acceptance test",
                "Start",
                ROOT / "docs/guides/full-acceptance.md",
            ),
            Page(
                "connect-agents",
                "Connect your agent",
                "Start",
                ROOT / "docs/guides/connect-agents.md",
            ),
        ],
    ),
    (
        "Operate",
        [
            Page("providers", "Providers", "Operate", ROOT / "docs/guides/providers.md"),
            Page(
                "provider-onboarding",
                "Provider onboarding",
                "Operate",
                ROOT / "docs/guides/provider-onboarding.md",
            ),
            Page("free-vs-paid", "Free vs Paid", "Operate", ROOT / "docs/guides/free-vs-paid.md"),
            Page("routing", "Routing", "Operate", ROOT / "docs/guides/routing.md"),
            Page("deadline", "Deadline planner", "Operate", ROOT / "docs/guides/deadline.md"),
            Page("privacy", "Privacy", "Operate", ROOT / "docs/guides/privacy.md"),
            Page("data-hub", "Data Hub", "Operate", ROOT / "docs/guides/data_hub.md"),
            Page(
                "operator-runbook",
                "Operator runbook",
                "Operate",
                ROOT / "docs/OPERATOR_RUNBOOK.md",
            ),
            Page(
                "production",
                "Production readiness",
                "Operate",
                ROOT / "docs/guides/production.md",
            ),
            Page(
                "troubleshooting",
                "Troubleshooting",
                "Operate",
                ROOT / "docs/guides/troubleshooting.md",
            ),
        ],
    ),
    (
        "Interfaces",
        [
            Page("studio", "Studio", "Interfaces", ROOT / "docs/guides/studio.md"),
            Page("desktop", "Desktop", "Interfaces", ROOT / "docs/guides/desktop.md"),
            Page("vscode", "VS Code", "Interfaces", ROOT / "docs/guides/vscode.md"),
            Page("remote", "Remote access", "Interfaces", ROOT / "docs/guides/remote.md"),
            Page("api", "API reference", "Interfaces", ROOT / "docs/api/reference.md"),
        ],
    ),
    (
        "Project",
        [
            Page("limitations", "Limitations", "Project", ROOT / "docs/LIMITATIONS.md"),
            Page("security", "Security", "Project", ROOT / "SECURITY.md"),
            Page("contributing", "Contributing", "Project", ROOT / "CONTRIBUTING.md"),
            Page(
                "release-checklist",
                "Release checklist",
                "Project",
                ROOT / "docs/RELEASE_CHECKLIST.md",
            ),
            Page("support", "Support", "Project", ROOT / "docs/SUPPORT.md"),
            Page("faq", "FAQ", "Project", ROOT / "docs/FAQ.md"),
            Page("glossary", "Glossary", "Project", ROOT / "docs/GLOSSARY.md"),
            Page("research", "Research", "Project", ROOT / "docs/research/README.md"),
        ],
    ),
    (
        "Deep dives",
        [
            Page(
                "part11",
                "PART_11 report",
                "Deep dives",
                ROOT / "docs/reports/part11.md",
            ),
            Page(
                "competitor-matrix",
                "Competitor matrix",
                "Deep dives",
                ROOT / "docs/research/competitor_matrix.md",
            ),
            Page(
                "literature-review",
                "Literature review",
                "Deep dives",
                ROOT / "docs/research/literature_review.md",
            ),
            Page(
                "provider-limits",
                "Provider limits",
                "Deep dives",
                ROOT / "docs/research/provider_limits.md",
            ),
            Page(
                "opencode-integration",
                "OpenCode integration",
                "Deep dives",
                ROOT / "docs/research/opencode_integration.md",
            ),
            Page(
                "research-notes",
                "Research notes",
                "Deep dives",
                ROOT / "docs/research/research_notes.md",
            ),
        ],
    ),
]


def _stash_code(match: re.Match[str], store: list[str]) -> str:
    store.append(f"<code>{html.escape(match.group(1), quote=False)}</code>")
    return f"\x00{len(store) - 1}\x00"


def _render_link(
    match: re.Match[str], slugs: set[str], assets: dict[str, str] | None = None
) -> str:
    label, url = match.group(1), match.group(2)
    target, fragment = url, ""
    if "#" in url:
        target, fragment = url.split("#", 1)
        fragment = f"#{fragment}"
    if assets is not None and target in assets:
        return f'<a href="{assets[target]}{fragment}">{label}</a>'
    base = Path(target).name
    stem = base[:-3].lower().replace("_", "-") if base.endswith(".md") else ""
    if stem in slugs:
        return f'<a href="{stem}.html{fragment}">{label}</a>'
    return f'<a href="{url}">{label}</a>'


def render_inline(text: str, slugs: set[str], assets: dict[str, str] | None = None) -> str:
    codes: list[str] = []
    text = _INLINE_CODE_RE.sub(lambda m: _stash_code(m, codes), text)
    text = html.escape(text, quote=False)
    text = _LINK_RE.sub(lambda m: _render_link(m, slugs, assets), text)
    text = _BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = _ITALIC_RE.sub(r"<em>\1</em>", text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text, count=1)
    return text


def _split_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _render_table(
    header: list[str],
    rows: list[list[str]],
    slugs: set[str],
    assets: dict[str, str] | None = None,
) -> str:
    head = "".join(f"<th>{render_inline(cell, slugs, assets)}</th>" for cell in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{render_inline(cell, slugs, assets)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    return "|" in lines[index] and bool(_TABLE_SEP_RE.match(lines[index + 1].strip()))


def _starts_block(lines: list[str], index: int) -> bool:
    line = lines[index]
    stripped = line.strip()
    return (
        bool(_HEADING_RE.match(line))
        or stripped.startswith("```")
        or bool(_UL_RE.match(line))
        or bool(_OL_RE.match(line))
        or stripped.startswith(">")
        or bool(_HR_RE.match(stripped))
        or stripped.startswith("|")
        or _is_table_start(lines, index)
    )


def render_markdown(text: str, slugs: set[str], assets: dict[str, str] | None = None) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    index = 0
    total = len(lines)
    while index < total:
        line = lines[index]
        if line.startswith("```"):
            index += 1
            code: list[str] = []
            while index < total and not lines[index].startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(code))}</code></pre>")
            continue
        if not line.strip():
            index += 1
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            body = render_inline(heading.group(2).strip(), slugs, assets)
            out.append(f"<h{level}>{body}</h{level}>")
            index += 1
            continue
        if _HR_RE.match(line.strip()):
            out.append("<hr>")
            index += 1
            continue
        if line.lstrip().startswith(">"):
            quote: list[str] = []
            while index < total and lines[index].lstrip().startswith(">"):
                quote.append(lines[index].lstrip()[1:].lstrip())
                index += 1
            inner = render_markdown(chr(10).join(quote), slugs, assets)
            out.append(f"<blockquote>{inner}</blockquote>")
            continue
        if _is_table_start(lines, index):
            header = _split_row(line)
            index += 2
            rows: list[list[str]] = []
            while index < total and "|" in lines[index] and lines[index].strip():
                rows.append(_split_row(lines[index]))
                index += 1
            out.append(_render_table(header, rows, slugs, assets))
            continue
        unordered = _UL_RE.match(line)
        if unordered:
            items: list[str] = []
            while index < total and _UL_RE.match(lines[index]):
                items.append(_UL_RE.match(lines[index]).group(1))  # type: ignore[union-attr]
                index += 1
            body = "".join(
                f"<li>{render_inline(item.strip(), slugs, assets)}</li>" for item in items
            )
            out.append(f"<ul>{body}</ul>")
            continue
        ordered = _OL_RE.match(line)
        if ordered:
            items = []
            while index < total and _OL_RE.match(lines[index]):
                items.append(_OL_RE.match(lines[index]).group(1))  # type: ignore[union-attr]
                index += 1
            body = "".join(
                f"<li>{render_inline(item.strip(), slugs, assets)}</li>" for item in items
            )
            out.append(f"<ol>{body}</ol>")
            continue
        paragraph: list[str] = [line.strip()]
        index += 1
        while index < total and lines[index].strip() and not _starts_block(lines, index):
            paragraph.append(lines[index].strip())
            index += 1
        body = render_inline(" ".join(paragraph), slugs, assets)
        out.append(f"<p>{body}</p>")
    return "\n".join(out)


def _download_markdown() -> str:
    manifest = json.loads((ROOT / "web" / "site" / "downloads.json").read_text(encoding="utf-8"))
    lines = [
        f"# Download Ops {manifest.get('version', '')}".strip(),
        "",
        "Ops is free and open source (MIT). Builds are **experimental** until a human verifies",
        "them on real hardware; Linux archives are smoke-tested in CI.",
        "",
        "| Platform | Arch | Format | Status | SHA-256 |",
        "|---|---|---|---|---|",
    ]
    for item in manifest.get("files", []):
        lines.append(
            f"| {item['platform']} | {item['arch']} | {item['kind']} | {item['status']} | "
            f"`{item['sha256'][:16]}…` |"
        )
    checksums = manifest.get("checksums", {})
    lines += [
        "",
        f"Verify every download against `{checksums.get('name', 'SHA256SUMS')}` from the same",
        "release before installing.",
        "",
        "## Install from source (Linux/macOS)",
        "",
        "```bash",
        "python3 -m venv .venv",
        ". .venv/bin/activate",
        'python -m pip install -e ".[dev]"',
        "ops start --mock",
        "ops status",
        "```",
        "",
        "## Install a packaged archive",
        "",
        "```bash",
        "tar -xzf ops-*-linux-*.tar.gz",
        "cd ops-*-linux-*",
        "./install.sh",
        "~/.ops/bin/ops --version",
        "```",
        "",
        "Windows and macOS archives are marked experimental. Read the release notes and",
        "`docs/LIMITATIONS.md` before relying on them.",
    ]
    return "\n".join(lines)


def _page_html(page: Page, body: str, nav_html: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page.title)} · Ops</title>
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="topbar">
  <a class="brand" href="index.html">Ops</a>
  <span class="tagline">Never stall at a free limit.</span>
  <a class="repo" href="{REPO_URL}">GitHub</a>
</header>
<div class="layout">
<nav class="sidebar">
{nav_html}
</nav>
<main class="content">
{body}
<footer>
  <p>Ops is MIT licensed. Ops works with OpenCode and other agents; it is not built by the
  OpenCode team. Evaluation numbers are synthetic unless a page says otherwise.</p>
  <p><a href="{REPO_URL}">Source</a> · <a href="limitations.html">Limitations</a> ·
  <a href="security.html">Security</a></p>
</footer>
</main>
</div>
</body>
</html>
"""


def _nav_html(active: str) -> str:
    parts: list[str] = []
    for section, pages in NAV:
        parts.append(f"<h4>{html.escape(section)}</h4>")
        parts.append("<ul>")
        for page in pages:
            css = ' class="active"' if page.slug == active else ""
            parts.append(f'<li><a{css} href="{page.slug}.html">{html.escape(page.title)}</a></li>')
        parts.append("</ul>")
    return "\n".join(parts)


STYLE = """\
:root { --fg:#1c1e21; --muted:#5b6470; --line:#e3e6ea; --accent:#0b5fff; --bg:#ffffff; }
* { box-sizing: border-box; }
body { margin:0; color:var(--fg); background:var(--bg);
  font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }
.topbar { display:flex; align-items:baseline; gap:1rem; padding:.75rem 1.25rem;
  border-bottom:1px solid var(--line); position:sticky; top:0; background:var(--bg); }
.brand { font-weight:700; font-size:1.25rem; color:var(--fg); text-decoration:none; }
.tagline { color:var(--muted); font-size:.9rem; flex:1; }
.repo { color:var(--accent); text-decoration:none; }
.layout { display:flex; align-items:flex-start; }
.sidebar { width:250px; flex:0 0 250px; padding:1.25rem; border-right:1px solid var(--line);
  position:sticky; top:49px; max-height:calc(100vh - 49px); overflow:auto; }
.sidebar h4 { margin:1rem 0 .35rem; font-size:.75rem; text-transform:uppercase;
  letter-spacing:.05em; color:var(--muted); }
.sidebar ul { list-style:none; margin:0; padding:0; }
.sidebar li { margin:.15rem 0; }
.sidebar a { color:var(--fg); text-decoration:none; display:block; padding:.2rem .4rem;
  border-radius:5px; }
.sidebar a:hover { background:#f2f4f7; }
.sidebar a.active { background:#e8f0ff; color:var(--accent); font-weight:600; }
.content { flex:1; min-width:0; max-width:900px; padding:1.5rem 2rem 4rem; }
h1 { font-size:1.9rem; line-height:1.25; }
h2 { margin-top:2rem; border-bottom:1px solid var(--line); padding-bottom:.3rem; }
a { color:var(--accent); }
code { background:#f2f4f7; padding:.1rem .3rem; border-radius:4px; font-size:.9em; }
pre { background:#0f172a; color:#e2e8f0; padding:1rem; border-radius:8px; overflow:auto; }
pre code { background:none; color:inherit; padding:0; }
table { border-collapse:collapse; width:100%; margin:1rem 0; font-size:.95rem; }
th, td { border:1px solid var(--line); padding:.45rem .6rem; text-align:left; vertical-align:top; }
thead th { background:#f7f8fa; }
blockquote { margin:1rem 0; padding:.5rem 1rem; border-left:3px solid var(--line);
  color:var(--muted); }
hr { border:none; border-top:1px solid var(--line); margin:2rem 0; }
footer { margin-top:3rem; padding-top:1rem; border-top:1px solid var(--line);
  color:var(--muted); font-size:.85rem; }
@media (max-width:820px) {
  .sidebar { display:none; }
  .content { padding:1rem; }
}
"""


def _collect_assets(markdown: str, source: Path | None, output: Path) -> dict[str, str]:
    if source is None:
        return {}
    mapping: dict[str, str] = {}
    for match in _LINK_RE.finditer(markdown):
        target = match.group(2).split("#", 1)[0]
        if Path(target).suffix.lower() not in _ASSET_SUFFIXES:
            continue
        candidate = (source.parent / target).resolve()
        if not candidate.is_file():
            continue
        shutil.copyfile(candidate, output / "assets" / candidate.name)
        mapping[target] = f"assets/{candidate.name}"
    return mapping


def check_local_links(output: Path) -> list[str]:
    """Return local href/src targets that do not exist in the generated site."""
    missing: list[str] = []
    for page in sorted(output.glob("*.html")):
        for target in _HREF_RE.findall(page.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "//", "#", "mailto:", "data:")):
                continue
            path = target.split("#", 1)[0].split("?", 1)[0]
            if not path:
                continue
            if ".." in Path(path).parts or not (output / path).exists():
                missing.append(f"{page.name}: {target}")
    return missing


def build(output: Path = DEFAULT_OUTPUT) -> list[Path]:
    sources = [page for _, pages in NAV for page in pages if page.source is not None]
    missing = [str(page.source) for page in sources if not page.source.is_file()]  # type: ignore[union-attr]
    if missing:
        raise FileNotFoundError("missing docs source(s): " + ", ".join(missing))
    slugs = {page.slug for _, pages in NAV for page in pages}
    if output.exists():
        shutil.rmtree(output)
    (output / "assets").mkdir(parents=True)
    (output / "assets" / "style.css").write_text(STYLE, encoding="utf-8")
    written: list[Path] = []
    for _, pages in NAV:
        for page in pages:
            if page.slug == "download":
                markdown = _download_markdown()
            elif page.source is not None:
                markdown = page.source.read_text(encoding="utf-8")
            else:
                markdown = f"# {page.title}\n"
            assets = _collect_assets(markdown, page.source, output)
            body = render_markdown(markdown, slugs, assets)
            target = output / f"{page.slug}.html"
            target.write_text(_page_html(page, body, _nav_html(page.slug)), encoding="utf-8")
            written.append(target)
    missing = check_local_links(output)
    if missing:
        raise ValueError("broken local link(s): " + "; ".join(missing[:20]))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    try:
        pages = build(Path(args.output))
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {len(pages)} pages to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
