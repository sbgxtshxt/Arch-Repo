#!/usr/bin/env python3
"""Generate a minimal landing page for the published pacman repository."""

from __future__ import annotations

import argparse
import html
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("site"))
    parser.add_argument("--repo", default="archrepo")
    parser.add_argument(
        "--server",
        default="https://example.github.io/Arch-Repo/$arch",
    )
    args = parser.parse_args()

    lines = [
        "<!doctype html>",
        '<meta charset="utf-8">',
        "<title>Arch-Repo pacman repository</title>",
        "<h1>Arch-Repo pacman repository</h1>",
        "<pre>",
        html.escape(f"[{args.repo}]"),
        "SigLevel = Required DatabaseRequired",
        html.escape(f"Server = {args.server}"),
        "</pre>",
        '<p><a href="archrepo.asc">Signing key</a></p>',
    ]
    for arch_dir in sorted(path for path in args.site.iterdir() if path.is_dir()):
        packages = sorted(
            path.name for path in arch_dir.glob("*.pkg.tar.zst")
        )
        if not packages:
            continue
        lines.append(f"<h2>{html.escape(arch_dir.name)}</h2>")
        lines.append("<ul>")
        for package in packages:
            name = html.escape(package)
            lines.append(f'<li><a href="{arch_dir.name}/{name}">{name}</a></li>')
        lines.append("</ul>")

    (args.site / "index.html").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
