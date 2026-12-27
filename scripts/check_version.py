#!/usr/bin/env python3
"""Verify XuBox version consistency, REFERENCES.md links, and path hygiene."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SEMVER_RE = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
XU_VER_RE = rf"{SEMVER_RE}(?:-(?:dev|rc)\.[1-9][0-9]*)?"


def tracked_files() -> list[Path]:
    try:
        raw = subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            stderr=subprocess.DEVNULL,
        )
        paths = []
        for entry in raw.split(b"\0"):
            if not entry:
                continue
            p = ROOT / entry.decode("utf-8", "surrogateescape")
            if p.is_file():
                paths.append(p)
        return paths
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]


def main() -> int:
    errors: list[str] = []

    version_file = ROOT / "VERSION"
    if not version_file.is_file():
        errors.append("VERSION: file missing")
        ver_file_val = ""
    else:
        ver_file_val = version_file.read_text(encoding="utf-8").strip()
        if not re.fullmatch(SEMVER_RE, ver_file_val):
            errors.append(f"VERSION: invalid semver {ver_file_val!r}")

    xu_xun_text = (ROOT / "xu.xun").read_text(encoding="utf-8")
    m_ver = re.search(r"^version:\s*!ver\s+([^\s]+)$", xu_xun_text, re.MULTILINE)
    m_xu = re.search(r"^xu:\s*!ver\s+([^\s]+)$", xu_xun_text, re.MULTILINE)
    if not m_ver:
        errors.append("xu.xun: missing `version: !ver X.Y.Z`")
        xun_ver = ""
    else:
        xun_ver = m_ver.group(1)
        if not re.fullmatch(SEMVER_RE, xun_ver):
            errors.append(f"xu.xun: invalid version {xun_ver!r}")
    if not m_xu:
        errors.append("xu.xun: missing `xu: !ver A.B.C`")
        xu_ver = ""
    else:
        xu_ver = m_xu.group(1)
        if not re.fullmatch(XU_VER_RE, xu_ver):
            errors.append(f"xu.xun: invalid xu SDK version {xu_ver!r}")

    types_text = (ROOT / "internal" / "core" / "types.xu").read_text(encoding="utf-8")
    m_const = re.search(r'^pub const XUBOX_VERSION = "([^"]+)"$', types_text, re.MULTILINE)
    if not m_const:
        errors.append('internal/core/types.xu: missing `pub const XUBOX_VERSION = "..."`')
        const_ver = ""
    else:
        const_ver = m_const.group(1)

    if ver_file_val and xun_ver and ver_file_val != xun_ver:
        errors.append(f"VERSION ({ver_file_val!r}) != xu.xun version ({xun_ver!r})")
    if ver_file_val and const_ver and ver_file_val != const_ver:
        errors.append(f"VERSION ({ver_file_val!r}) != internal/core/types.xu XUBOX_VERSION ({const_ver!r})")

    refs_file = ROOT / "REFERENCES.md"
    if not refs_file.is_file():
        errors.append("REFERENCES.md: missing at repository root")
    for readme_name in ("README.md", "README.zh-CN.md"):
        rp = ROOT / readme_name
        if not rp.is_file():
            errors.append(f"{readme_name}: missing at repository root")
        elif "REFERENCES.md" not in rp.read_text(encoding="utf-8"):
            errors.append(f"{readme_name}: missing link to REFERENCES.md")

    forbidden = ("/" + "Users/" + "dmy", "qo" + "rm")
    skip_rel = {
        "scripts/check_version.py",
        "AGENTS.md",
        "GITHUB_IDENTITY.local.md",
        "CLAUDE.md",
    }
    text_suffixes = {".xu", ".xun", ".py", ".md", ".yml", ".yaml", ".sh", ".entitlements"}
    for p in sorted(tracked_files()):
        rel = p.relative_to(ROOT).as_posix()
        if rel in skip_rel or rel.startswith(("docs/", "dist/", "build/", "XuBox.app/")):
            continue
        if p.name != "Makefile" and p.suffix.lower() not in text_suffixes:
            continue
        content = p.read_text(encoding="utf-8", errors="ignore")
        for token in forbidden:
            if token in content:
                errors.append(f"{rel}: forbidden local/identity token {token!r}")

    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    print(f"PASS: XuBox version {ver_file_val} (xu {xu_ver}), REFERENCES.md links, and hygiene verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
