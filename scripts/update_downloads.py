#!/usr/bin/env python3
"""Generate web/site/downloads.json from built release artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ops import __version__  # noqa: E402

DEFAULT_REPOSITORY = "ops-local/ops"
DEFAULT_REQUIREMENTS: dict[str, str] = {
    "linux": "x86_64, glibc-based distribution, Python 3.12+ for source builds",
    "windows": "Windows 10/11 x86_64",
    "macos": "macOS 12+ (arm64 or x86_64), unsigned archive",
    "android": "Chrome on Android 9+, HTTPS or localhost for install",
}
ARCHIVE_RE = re.compile(
    r"^ops-(?P<version>[^-]+)-(?P<platform>linux|macos|windows)-(?P<arch>[^.]+)"
    r"\.(?P<kind>tar\.gz|zip)$"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(
    dist: Path,
    *,
    version: str,
    repository: str,
    tag: str,
    tested: set[str],
) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for artifact in sorted(dist.iterdir()) if dist.exists() else []:
        match = ARCHIVE_RE.match(artifact.name)
        if not match or not artifact.is_file():
            continue
        platform = match.group("platform")
        files.append(
            {
                "platform": platform,
                "arch": match.group("arch"),
                "kind": match.group("kind"),
                "name": artifact.name,
                "url": (f"https://github.com/{repository}/releases/download/{tag}/{artifact.name}"),
                "sha256": sha256(artifact),
                "status": "tested" if platform in tested else "experimental",
            }
        )
    checksum = dist / "SHA256SUMS"
    manifest: dict[str, Any] = {
        "version": version,
        "tag": tag,
        "repository": repository,
        "generated_by": "scripts/update_downloads.py",
        "requirements": DEFAULT_REQUIREMENTS,
        "files": files,
        "checksums": {
            "name": "SHA256SUMS",
            "url": f"https://github.com/{repository}/releases/download/{tag}/SHA256SUMS",
            "sha256": sha256(checksum) if checksum.exists() else None,
        },
        "notes": [
            "Linux archives are tested in CI on a clean Ubuntu runner.",
            "Windows and macOS archives are EXPERIMENTAL until a human tests them.",
            "Android uses the installable Studio PWA; no provider keys are stored on the phone.",
        ],
    }
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", default=str(ROOT / "dist"))
    parser.add_argument("--output", default=str(ROOT / "web" / "site" / "downloads.json"))
    parser.add_argument("--version", default=__version__)
    parser.add_argument("--repository", default=DEFAULT_REPOSITORY)
    parser.add_argument("--tag", default=None)
    parser.add_argument(
        "--tested",
        default="",
        help="comma-separated platforms with verified artifacts (e.g. linux)",
    )
    args = parser.parse_args(argv)
    tag = args.tag or f"v{args.version}"
    tested = {item.strip() for item in args.tested.split(",") if item.strip()}
    manifest = build_manifest(
        Path(args.dist),
        version=args.version,
        repository=args.repository,
        tag=tag,
        tested=tested,
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {output} with {len(manifest['files'])} artifact(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
