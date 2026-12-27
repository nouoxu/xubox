#!/usr/bin/env python3
"""Validate and package XuBox CLI and Desktop binaries across all platforms."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import struct
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]

CLI_TARGETS = (
    "macos-arm64",
    "macos-x64",
    "linux-x64",
    "linux-arm64",
    "linux-riscv64",
    "linux-loongarch64",
    "windows-x64",
    "windows-arm64",
)

DESKTOP_TARGETS = (
    "macos-arm64",
    "macos-x64",
    "linux-x64",
    "linux-arm64",
    "windows-x64",
    "windows-arm64",
)

TARGET_LABELS = {
    "macos-arm64": "macOS Apple Silicon (arm64)",
    "macos-x64": "macOS Intel (x86_64)",
    "linux-x64": "Linux x86_64",
    "linux-arm64": "Linux AArch64 (arm64)",
    "linux-riscv64": "Linux RISC-V 64 (riscv64)",
    "linux-loongarch64": "Linux LoongArch64 (loongarch64)",
    "windows-x64": "Windows x86_64",
    "windows-arm64": "Windows ARM64",
}

ELF_MACHINES = {
    "linux-x64": 62,
    "linux-arm64": 183,
    "linux-riscv64": 243,
    "linux-loongarch64": 258,
}

MACHO_CPUTYPES = {
    "macos-arm64": 0x0100000C,
    "macos-x64": 0x01000007,
}

PE_MACHINES = {
    "windows-x64": 0x8664,
    "windows-arm64": 0xAA64,
}


def host_target() -> str:
    sys_map = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}
    arch_map = {"arm64": "arm64", "ARM64": "arm64", "aarch64": "arm64", "x86_64": "x64", "AMD64": "x64"}
    s = sys_map.get(platform.system())
    a = arch_map.get(platform.machine())
    if not s or not a:
        raise SystemExit(f"Unsupported host: {platform.system()} {platform.machine()}")
    return f"{s}-{a}"


def read_xubox_version() -> str:
    text = (ROOT / "xu.xun").read_text(encoding="utf-8")
    m = re.search(r"^version:\s*!ver\s+([^\s]+)$", text, re.MULTILINE)
    if not m:
        raise SystemExit("Unable to read `version: !ver ...` from xu.xun")
    return m.group(1)


def read_xu_version() -> str:
    text = (ROOT / "xu.xun").read_text(encoding="utf-8")
    m = re.search(r"^xu:\s*!ver\s+([^\s]+)$", text, re.MULTILINE)
    if not m:
        raise SystemExit("Unable to read `xu: !ver ...` from xu.xun")
    return m.group(1)


def cli_archive_name(version: str, target: str) -> str:
    ext = "zip" if target.startswith("windows-") else "tar.gz"
    return f"xubox-{version}-{target}.{ext}"


def desktop_archive_name(version: str, target: str) -> str:
    if target.startswith("macos-"):
        return f"XuBox-{version}-{target}-app.tar.gz"
    if target.startswith("windows-"):
        return f"XuBox-{version}-{target}-desktop.zip"
    return f"XuBox-{version}-{target}-desktop.tar.gz"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def write_sha256_entry(sums_file: Path, artifact: Path) -> None:
    digest = file_sha256(artifact)
    entries: dict[str, str] = {}
    if sums_file.is_file():
        for line in sums_file.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                entries[parts[1].lstrip("*")] = parts[0]
    entries[artifact.name] = digest
    sums_file.write_text("\n".join(f"{entries[k]}  {k}" for k in sorted(entries)) + "\n", encoding="utf-8")


def validate_binary(path: Path, target: str, is_desktop: bool = False) -> None:
    if not path.is_file() or path.stat().st_size <= 0:
        raise SystemExit(f"Missing or empty binary: {path}")
    data = path.read_bytes()
    if target in ELF_MACHINES:
        if len(data) < 20 or data[:4] != b"\x7fELF":
            raise SystemExit(f"{path}: expected ELF header for {target}")
        e_machine = struct.unpack_from("<H", data, 18)[0]
        if e_machine != ELF_MACHINES[target]:
            raise SystemExit(f"{path}: ELF e_machine={e_machine}, expected {ELF_MACHINES[target]} ({target})")
    elif target in MACHO_CPUTYPES:
        if len(data) < 8 or data[:4] != b"\xcf\xfa\xed\xfe":
            raise SystemExit(f"{path}: expected Mach-O 64-bit header for {target}")
        cputype = struct.unpack_from("<I", data, 4)[0]
        if cputype != MACHO_CPUTYPES[target]:
            raise SystemExit(f"{path}: Mach-O cputype={hex(cputype)}, expected {hex(MACHO_CPUTYPES[target])} ({target})")
    elif target in PE_MACHINES:
        if len(data) < 0x40 or data[:2] != b"MZ":
            raise SystemExit(f"{path}: expected PE MZ header for {target}")
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if pe_off + 24 > len(data) or data[pe_off:pe_off + 4] != b"PE\x00\x00":
            raise SystemExit(f"{path}: invalid PE signature offset for {target}")
        machine = struct.unpack_from("<H", data, pe_off + 4)[0]
        if machine != PE_MACHINES[target]:
            raise SystemExit(f"{path}: PE machine={hex(machine)}, expected {hex(PE_MACHINES[target])} ({target})")
        if is_desktop:
            opt_off = pe_off + 24
            if opt_off + 70 > len(data):
                raise SystemExit(f"{path}: truncated PE optional header")
            subsystem = struct.unpack_from("<H", data, opt_off + 68)[0]
            if subsystem != 2:
                raise SystemExit(f"{path}: expected PE GUI subsystem (2), got {subsystem}")
    else:
        raise SystemExit(f"Unsupported validation target: {target}")
    kind = "Desktop" if is_desktop else "CLI"
    print(f"PASS: verified {target} {kind} binary {path} ({len(data)} bytes)")


def copy_common_docs_and_examples(stage: Path) -> None:
    for name in ("config.xun", "LICENSE", "README.md", "README.zh-CN.md", "REFERENCES.md"):
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, stage / name)
    ex_src = ROOT / "examples"
    if ex_src.is_dir():
        ex_dst = stage / "examples"
        ex_dst.mkdir(parents=True, exist_ok=True)
        for item in sorted(ex_src.glob("*.xun")):
            shutil.copy2(item, ex_dst / item.name)


def make_archive(out_dir: Path, stage: Path, arch_name: str) -> Path:
    arch = out_dir / arch_name
    if arch.exists():
        arch.unlink()
    if arch_name.endswith(".zip"):
        with zipfile.ZipFile(arch, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(out_dir))
    else:
        with tarfile.open(arch, "w:gz") as tf:
            tf.add(stage, arcname=stage.name)
    write_sha256_entry(out_dir / "SHA256SUMS.txt", arch)
    print(f"PASS: created archive {arch}")
    return arch


def default_guest_arch_for(target: str) -> str:
    return "arm64" if target == "macos-arm64" else "x64"


def resolve_default_cli(target: str) -> Path:
    ext = ".exe" if target.startswith("windows-") else ""
    candidates = [
        ROOT / "build" / f"xubox-{target}{ext}",
        ROOT / "build" / f"xubox{ext}",
        ROOT / "dist" / f"xubox-{target}{ext}",
        ROOT / f"xubox{ext}",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise SystemExit(f"Could not locate CLI binary for {target}; pass --bin")


def resolve_default_desktop(target: str) -> Path:
    if target.startswith("macos-"):
        candidates = [ROOT / "build" / "XuBox.app", ROOT / "XuBox.app"]
    elif target.startswith("windows-"):
        candidates = [ROOT / "build" / "XuBox.exe", ROOT / "dist" / "XuBox.exe"]
    else:
        candidates = [ROOT / "build" / "xubox-desktop", ROOT / "dist" / f"xubox-desktop-{target}"]
    for c in candidates:
        if c.exists():
            return c
    raise SystemExit(f"Could not locate Desktop binary/bundle for {target}; pass --desktop-path")


def package_cli(out_dir: Path, target: str, version: str, cli_bin: Path, guest_bin: Path | None, archive: bool) -> None:
    validate_binary(cli_bin, target, is_desktop=False)
    stage = out_dir / f"xubox-{version}-{target}"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    dst_name = "xubox.exe" if target.startswith("windows-") else "xubox"
    dst_bin = stage / dst_name
    shutil.copy2(cli_bin, dst_bin)
    if not target.startswith("windows-"):
        dst_bin.chmod(0o755)

    if guest_bin is not None:
        g_arch = default_guest_arch_for(target)
        validate_binary(guest_bin, f"linux-{g_arch}", is_desktop=False)
        dst_guest = stage / f"xubox-linux-{g_arch}"
        shutil.copy2(guest_bin, dst_guest)
        dst_guest.chmod(0o755)

    copy_common_docs_and_examples(stage)
    if archive:
        make_archive(out_dir, stage, cli_archive_name(version, target))


def ensure_plist_no_app_sleep(plist_path: Path) -> None:
    with plist_path.open("rb") as f:
        data = plistlib.load(f)
    data["NSAppSleepDisabled"] = True
    with plist_path.open("wb") as f:
        plistlib.dump(data, f, fmt=plistlib.FMT_XML)


def package_desktop(
    out_dir: Path,
    target: str,
    version: str,
    desktop_path: Path,
    cli_bin: Path | None,
    guest_bin: Path | None,
    archive: bool,
) -> None:
    if target not in DESKTOP_TARGETS:
        raise SystemExit(f"Desktop packaging is not supported for target {target!r}")

    if target.startswith("macos-"):
        if not desktop_path.is_dir():
            raise SystemExit(f"Expected macOS .app bundle directory: {desktop_path}")
        stage_app = out_dir / "XuBox.app"
        if stage_app.exists():
            shutil.rmtree(stage_app)
        shutil.copytree(desktop_path, stage_app, symlinks=True)

        exe = stage_app / "Contents" / "MacOS" / "XuBox"
        validate_binary(exe, target, is_desktop=True)
        exe.chmod(0o755)

        res_dir = stage_app / "Contents" / "Resources"
        res_dir.mkdir(parents=True, exist_ok=True)
        if guest_bin is not None:
            g_arch = default_guest_arch_for(target)
            validate_binary(guest_bin, f"linux-{g_arch}", is_desktop=False)
            dst_guest = res_dir / f"xubox-linux-{g_arch}"
            shutil.copy2(guest_bin, dst_guest)
            dst_guest.chmod(0o755)
        cfg_src = ROOT / "config.xun"
        if cfg_src.is_file():
            shutil.copy2(cfg_src, res_dir / "config.xun")

        plist_path = stage_app / "Contents" / "Info.plist"
        if plist_path.is_file():
            ensure_plist_no_app_sleep(plist_path)

        if platform.system() == "Darwin" and shutil.which("codesign"):
            ent = ROOT / "brand" / "xubox.entitlements"
            cmd = ["codesign", "--force", "--sign", "-"]
            if ent.is_file():
                cmd += ["--entitlements", str(ent)]
            cmd += ["--identifier", "org.xulang.XuBox", str(stage_app)]
            subprocess.run(cmd, check=True)
        if archive:
            make_archive(out_dir, stage_app, desktop_archive_name(version, target))
        return

    stage = out_dir / f"XuBox-{version}-{target}-desktop"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)

    if target.startswith("linux-"):
        validate_binary(desktop_path, target, is_desktop=True)
        dst_app = stage / "xubox-desktop"
        shutil.copy2(desktop_path, dst_app)
        dst_app.chmod(0o755)
        if cli_bin is not None:
            validate_binary(cli_bin, target, is_desktop=False)
            dst_cli = stage / "xubox"
            shutil.copy2(cli_bin, dst_cli)
            dst_cli.chmod(0o755)
        icon_src = ROOT / "brand" / "icon.png"
        if icon_src.is_file():
            shutil.copy2(icon_src, stage / "icon.png")
        desktop_entry = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=XuBox\n"
            "GenericName=Container Engine\n"
            "Comment=Pure-Xu Cross-Platform Container Engine & Desktop Workbench\n"
            "Exec=xubox-desktop\n"
            "Icon=xubox\n"
            "Terminal=false\n"
            "Categories=Development;System;\n"
        )
        (stage / "xubox.desktop").write_text(desktop_entry, encoding="utf-8")
        copy_common_docs_and_examples(stage)
        if archive:
            make_archive(out_dir, stage, desktop_archive_name(version, target))
        return

    # Windows desktop bundle
    validate_binary(desktop_path, target, is_desktop=True)
    shutil.copy2(desktop_path, stage / "XuBox.exe")
    if cli_bin is not None:
        validate_binary(cli_bin, target, is_desktop=False)
        # Distinct name avoids NTFS case-insensitive collision with XuBox.exe
        shutil.copy2(cli_bin, stage / "xubox-cli.exe")
    if guest_bin is not None:
        g_arch = default_guest_arch_for(target)
        validate_binary(guest_bin, f"linux-{g_arch}", is_desktop=False)
        shutil.copy2(guest_bin, stage / f"xubox-linux-{g_arch}")
    copy_common_docs_and_examples(stage)
    if archive:
        make_archive(out_dir, stage, desktop_archive_name(version, target))


def assemble_release(
    staged_dir: Path,
    out_dir: Path,
    tag: str,
    commit: str,
    receipt_path: Path | None,
    custom_notes_path: Path | None,
) -> None:
    if not staged_dir.is_dir():
        raise SystemExit(f"Staged directory does not exist: {staged_dir}")
    version = read_xubox_version()
    xu_ver = read_xu_version()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    discovered: dict[str, Path] = {}
    for p in sorted(staged_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        if p.name.endswith(".tar.gz") or p.suffix == ".zip":
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", p.name):
                raise SystemExit(f"Unsafe archive name: {p.name!r}")
            if p.stat().st_size <= 0:
                raise SystemExit(f"Empty archive file: {p}")
            if p.name in discovered:
                raise SystemExit(f"Duplicate staged archive: {p.name}")
            discovered[p.name] = p

    expected: list[tuple[str, str]] = []
    for t in CLI_TARGETS:
        expected.append((f"{TARGET_LABELS[t]} CLI", cli_archive_name(version, t)))
    for t in DESKTOP_TARGETS:
        expected.append((f"{TARGET_LABELS[t]} Desktop", desktop_archive_name(version, t)))

    missing = [name for _, name in expected if name not in discovered]
    if missing:
        raise SystemExit(f"Missing expected release archive(s): {', '.join(missing)}")

    archive_paths: list[Path] = []
    for name in sorted(discovered):
        dst = out_dir / name
        shutil.copy2(discovered[name], dst)
        archive_paths.append(dst)

    sums_file = out_dir / "SHA256SUMS.txt"
    sums_file.write_text("".join(f"{file_sha256(p)}  {p.name}\n" for p in archive_paths), encoding="utf-8")

    lines = [
        f"# XuBox {tag}",
        "",
        f"- **XuBox version**: `{version}`",
        f"- **Pinned Xu SDK**: `v{xu_ver}`",
        f"- **Source commit**: `{commit}`",
        "",
    ]
    if custom_notes_path is not None and custom_notes_path.is_file():
        custom = custom_notes_path.read_text(encoding="utf-8").strip()
        if custom:
            lines += ["## Highlights", "", custom, ""]

    lines += [
        "## Platform & Architecture Artifacts",
        "",
        "| Platform / Artifact | Archive | SHA-256 |",
        "| --- | --- | --- |",
    ]
    for label, name in expected:
        digest = file_sha256(out_dir / name)
        lines.append(f"| {label} | `{name}` | `{digest}` |")

    lines += [
        "",
        "## Checksum Verification",
        "",
        "```sh",
        "shasum -a 256 -c SHA256SUMS.txt   # macOS",
        "sha256sum -c SHA256SUMS.txt       # Linux",
        "```",
        "",
    ]
    (out_dir / "RELEASE_NOTES.md").write_text("\n".join(lines), encoding="utf-8")

    if receipt_path is not None:
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        assets_meta = {
            p.name: {"size": p.stat().st_size, "sha256": file_sha256(p)}
            for p in sorted(out_dir.iterdir())
            if p.is_file() and p.name != "RELEASE_NOTES.md"
        }
        receipt = {
            "tag": tag,
            "version": version,
            "source_commit": commit,
            "assets": assets_meta,
        }
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"PASS: assembled {len(archive_paths)} archive(s) and SHA256SUMS.txt in {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="host", help="Target platform or 'host'")
    parser.add_argument("--bin", type=Path, default=None, help="Path to compiled CLI binary")
    parser.add_argument("--guest-bin", type=Path, default=None, help="Path to Linux micro-VM guest binary")
    parser.add_argument("--desktop-path", type=Path, default=None, help="Path to Desktop binary or .app bundle")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "build" / "dist", help="Output directory")
    parser.add_argument("--cli", action="store_true", help="Package CLI artifact")
    parser.add_argument("--desktop", action="store_true", help="Package Desktop artifact")
    parser.add_argument("--archive", action="store_true", help="Create .tar.gz / .zip archive and SHA256SUMS.txt")
    parser.add_argument("--assemble", action="store_true", help="Assemble all staged release archives")
    parser.add_argument("--staged-dir", type=Path, default=None, help="Input directory with staged archives")
    parser.add_argument("--tag", default=None, help="Release tag (e.g. v0.1.1)")
    parser.add_argument("--commit", default="", help="Source commit SHA")
    parser.add_argument("--receipt", type=Path, default=None, help="Output validation receipt JSON path")
    parser.add_argument("--custom-notes", type=Path, default=None, help="Optional highlights markdown file")
    args = parser.parse_args()

    if args.assemble:
        if args.staged_dir is None:
            raise SystemExit("--assemble requires --staged-dir")
        ver = read_xubox_version()
        assemble_release(
            staged_dir=args.staged_dir.resolve(),
            out_dir=args.out_dir.resolve(),
            tag=args.tag or f"v{ver}",
            commit=args.commit.strip(),
            receipt_path=args.receipt.resolve() if args.receipt else None,
            custom_notes_path=args.custom_notes.resolve() if args.custom_notes else None,
        )
        return 0

    if not args.cli and not args.desktop:
        raise SystemExit("Specify at least one of --cli, --desktop, or --assemble")

    target = host_target() if args.target == "host" else args.target
    if target not in CLI_TARGETS:
        raise SystemExit(f"Unknown target {target!r}; choose from {', '.join(CLI_TARGETS)}")

    version = read_xubox_version()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    guest_bin = args.guest_bin.resolve() if args.guest_bin else None
    cli_bin = args.bin.resolve() if args.bin else None

    if args.cli:
        if cli_bin is None:
            cli_bin = resolve_default_cli(target)
        package_cli(out_dir, target, version, cli_bin, guest_bin, args.archive)
    if args.desktop:
        dpath = args.desktop_path.resolve() if args.desktop_path else resolve_default_desktop(target)
        package_desktop(out_dir, target, version, dpath, cli_bin, guest_bin, args.archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
