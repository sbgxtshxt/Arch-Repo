#!/usr/bin/env python3
"""Update -bin PKGBUILDs from upstream GitHub Releases.

Only single-source PKGBUILDs are supported. For each package in packages.toml
the newest stable release with a unique matching asset is selected; if its
version differs from the PKGBUILD, pkgver/pkgrel/sha256sums are rewritten.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API = "https://api.github.com"
USER_AGENT = "Arch-Repo-updater"


class UpdateError(RuntimeError):
    """User-facing updater failure."""


def github_token() -> str | None:
    """Return a GitHub token from the environment or an existing gh login."""
    for name in ("GH_TOKEN", "GITHUB_TOKEN"):
        value = os.environ.get(name)
        if value:
            return value
    gh = shutil.which("gh")
    if not gh:
        return None
    result = subprocess.run(
        [gh, "auth", "token"], capture_output=True, text=True, check=False
    )
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    return None


def api_get(url: str, token: str | None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise UpdateError(f"GitHub API {exc.code} for {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise UpdateError(f"Network error for {url}: {exc.reason}") from exc


def version_key(version: str) -> tuple[tuple[int, int, str], ...]:
    """Return a sortable key for simple dotted/hyphenated versions."""
    key: list[tuple[int, int, str]] = []
    for part in re.split(r"[._+-]", version):
        for token in re.findall(r"\d+|[A-Za-z]+", part):
            if token.isdigit():
                key.append((1, int(token), ""))
            else:
                key.append((0, 0, token.lower()))
    return tuple(key)


def normalize_version(tag: str, prefix: str) -> str:
    version = tag
    if prefix and version.startswith(prefix):
        version = version[len(prefix) :]
    if not re.fullmatch(r"[0-9][A-Za-z0-9._+~-]*", version):
        raise UpdateError(f"Unsupported release tag/version: {tag!r}")
    return version


def fetch_releases(upstream: str, token: str | None) -> list[dict[str, Any]]:
    releases: list[dict[str, Any]] = []
    for page in range(1, 6):
        url = f"{API}/repos/{upstream}/releases?per_page=100&page={page}"
        batch = api_get(url, token)
        if not isinstance(batch, list):
            raise UpdateError(f"Unexpected GitHub releases response for {upstream}")
        releases.extend(batch)
        if len(batch) < 100:
            break
    return releases


def select_release(
    name: str,
    releases: list[dict[str, Any]],
    asset_pattern: str,
    tag_prefix: str,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    candidates: list[tuple[tuple[tuple[int, int, str], ...], str, dict, dict]] = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name") or ""
        try:
            version = normalize_version(tag, tag_prefix)
        except UpdateError:
            continue
        pattern = asset_pattern.replace("{version}", version)
        matches = [
            asset
            for asset in release.get("assets", [])
            if fnmatch.fnmatchcase(asset.get("name", ""), pattern)
        ]
        if not matches:
            continue
        if len(matches) != 1:
            names = ", ".join(asset.get("name", "?") for asset in matches)
            raise UpdateError(
                f"{name}: asset pattern {asset_pattern!r} matched multiple "
                f"assets in {tag}: {names}"
            )
        candidates.append(
            (version_key(version), version, release, matches[0])
        )
    if not candidates:
        raise UpdateError(
            f"{name}: no stable release asset matched {asset_pattern!r}"
        )
    candidates.sort(key=lambda item: item[0])
    _, version, release, asset = candidates[-1]
    return version, release, asset


def asset_sha256(asset: dict[str, Any]) -> str:
    digest = asset.get("digest")
    if isinstance(digest, str) and digest.startswith("sha256:"):
        value = digest.split(":", 1)[1]
        if re.fullmatch(r"[0-9a-f]{64}", value):
            return value
    url = asset.get("browser_download_url")
    if not isinstance(url, str):
        raise UpdateError(f"Asset {asset.get('name')!r} has no download URL")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest_obj = hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            while chunk := response.read(1024 * 1024):
                digest_obj.update(chunk)
    except urllib.error.URLError as exc:
        raise UpdateError(f"Failed to download {url}: {exc.reason}") from exc
    return digest_obj.hexdigest()


def read_pkgver(text: str) -> str:
    match = re.search(r"(?m)^pkgver=(\S+)\s*$", text)
    if not match:
        raise UpdateError("PKGBUILD has no pkgver= line")
    return match.group(1)


def rewrite_pkgbuild(text: str, name: str, version: str, sha256: str) -> str:
    pkgname_match = re.search(r"(?m)^pkgname=(\S+)\s*$", text)
    if not pkgname_match or pkgname_match.group(1) != name:
        raise UpdateError(
            f"PKGBUILD pkgname does not match packages.toml entry {name!r}"
        )
    if not re.search(r"(?m)^pkgver=.*$", text):
        raise UpdateError("PKGBUILD has no pkgver= line")
    if not re.search(r"(?m)^pkgrel=.*$", text):
        raise UpdateError("PKGBUILD has no pkgrel= line")

    source_match = re.search(r"(?ms)^source=\((.*?)\)", text)
    if not source_match:
        raise UpdateError("PKGBUILD has no source=() array")
    source_tokens = [
        token
        for token in re.findall(
            r"'[^']*'|\"[^\"]*\"|\S+", source_match.group(1)
        )
        if token and not token.startswith("#")
    ]
    if len(source_tokens) != 1:
        raise UpdateError(
            "Only single-source -bin PKGBUILDs are supported "
            f"(found {len(source_tokens)} source entries)"
        )

    if not re.search(r"(?ms)^sha256sums=\(.*?\)", text):
        raise UpdateError("PKGBUILD has no sha256sums=() array")

    text = re.sub(
        r"(?m)^pkgver=.*$", f"pkgver={version}", text, count=1
    )
    text = re.sub(r"(?m)^pkgrel=.*$", "pkgrel=1", text, count=1)
    text = re.sub(
        r"(?ms)^sha256sums=\(.*?\)",
        f"sha256sums=('{sha256}')",
        text,
        count=1,
    )
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "packages.toml",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report available updates without modifying PKGBUILDs",
    )
    args = parser.parse_args()

    root = args.config.resolve().parent
    try:
        config = tomllib.loads(args.config.read_text(encoding="utf-8"))
        packages = config.get("package") or []
        if not packages:
            raise UpdateError(f"No [[package]] entries in {args.config}")
        token = github_token()
        changed: list[str] = []
        for entry in packages:
            name = entry["name"]
            upstream = entry["upstream"]
            asset_pattern = entry["asset"]
            tag_prefix = entry.get("tag_prefix", "v")
            pkgbuild_path = root / entry["pkgbuild"]
            if not pkgbuild_path.is_file():
                raise UpdateError(f"Missing PKGBUILD: {pkgbuild_path}")

            text = pkgbuild_path.read_text(encoding="utf-8")
            current = read_pkgver(text)
            releases = fetch_releases(upstream, token)
            version, _, asset = select_release(
                name, releases, asset_pattern, tag_prefix
            )
            if version == current:
                print(f"==> {name}: {version} (up to date)")
                continue

            sha256 = asset_sha256(asset)
            updated = rewrite_pkgbuild(text, name, version, sha256)
            print(
                f"==> {name}: {current} -> {version} "
                f"({asset.get('name')}, sha256 {sha256[:12]}...)"
            )
            if not args.check:
                pkgbuild_path.write_text(updated, encoding="utf-8")
            changed.append(name)
    except (UpdateError, OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    changed_flag = "true" if changed else "false"
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"changed={changed_flag}\n")
            output.write(f"packages={','.join(changed)}\n")
    print(f"changed={changed_flag} packages={','.join(changed) or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
