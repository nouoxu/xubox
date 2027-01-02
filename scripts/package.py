#!/usr/bin/env python3
"""Validate and package XuBox CLI and Desktop binaries across all platforms."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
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
import tempfile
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


def macos_dmg_name(version: str, target: str) -> str:
    return f"XuBox-{version}-{target}.dmg"


def macos_pkg_name(version: str, target: str) -> str:
    return f"XuBox-{version}-{target}.pkg"


def windows_installer_name(version: str, target: str) -> str:
    return f"XuBox-{version}-{target}-setup.exe"


LINUX_ARCH_MAP = {
    "linux-x64": ("amd64", "x86_64"),
    "linux-arm64": ("arm64", "aarch64"),
    "linux-riscv64": ("riscv64", "riscv64"),
    "linux-loongarch64": ("loong64", "loongarch64"),
}


def linux_installer_name(version: str, target: str) -> str:
    return f"XuBox-{version}-{target}-setup"


def linux_deb_name(version: str, target: str) -> str:
    deb_arch, _ = LINUX_ARCH_MAP[target]
    return f"xubox_{version}_{deb_arch}.deb"


def linux_rpm_name(version: str, target: str) -> str:
    _, rpm_arch = LINUX_ARCH_MAP[target]
    return f"xubox-{version}-1.{rpm_arch}.rpm"


def find_xu_compiler() -> str:
    env_xu = os.environ.get("XU")
    if env_xu and Path(env_xu).is_file():
        return env_xu
    for rel in ("../xu/bin", "../../ripetap/xu/bin"):
        cand = (ROOT / rel / ("xu.exe" if platform.system() == "Windows" else "xu")).resolve()
        if cand.is_file():
            return str(cand)
    which_xu = shutil.which("xu")
    if which_xu:
        return which_xu
    raise SystemExit("Xu compiler not found; set XU or add xu to PATH")


def xu_build_env() -> dict[str, str]:
    env = os.environ.copy()
    if "XU_ROOT" not in env:
        for rel in ("../xu", "../../ripetap/xu"):
            cand = (ROOT / rel).resolve()
            if (cand / "src").is_dir():
                env["XU_ROOT"] = str(cand)
                env["XU_STDLIB_ROOT"] = str(cand / "src")
                env["XUPATH"] = str(cand / "src")
                break
    return env


def verify_pe_xupack_installer(setup_exe: Path, target: str, xu_bin: str, env: dict[str, str]) -> None:
    if not setup_exe.is_file() or setup_exe.stat().st_size <= 0:
        raise SystemExit(f"Expected Windows installer not produced: {setup_exe}")
    data = setup_exe.read_bytes()
    if len(data) < 0x80 or data[:2] != b"MZ":
        raise SystemExit(f"Windows installer is not a valid PE/MZ executable: {setup_exe}")
    pe_off = int.from_bytes(data[0x3C:0x40], "little")
    if pe_off + 6 > len(data) or data[pe_off:pe_off + 4] != b"PE\x00\x00":
        raise SystemExit(f"Invalid PE header in Windows installer: {setup_exe}")
    machine = int.from_bytes(data[pe_off + 4:pe_off + 6], "little")
    exp_machine = 0xAA64 if target == "windows-arm64" else 0x8664
    if machine != exp_machine:
        raise SystemExit(f"Unexpected PE machine {hex(machine)} for {target} (expected {hex(exp_machine)}) in {setup_exe}")
    if not data.endswith(b"XUPACK02"):
        raise SystemExit(f"Windows installer missing XUPACK02 trailer: {setup_exe}")
    res = subprocess.run(
        [xu_bin, "setup", "inspect", str(setup_exe.resolve()), "--verify", "--json"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise SystemExit(
            f"xu setup inspect --verify failed (rc={res.returncode}) for {setup_exe}:\n"
            f"{res.stdout}\n{res.stderr}"
        )
    stdout = res.stdout.strip()
    if stdout.startswith("{"):
        info = json.loads(stdout)
        verify_msg = str(info.get("verify", ""))
        if not verify_msg.startswith("OK"):
            raise SystemExit(f"xu setup inspect verification failed for {setup_exe}: {verify_msg!r}")


def build_windows_installer(
    out_dir: Path,
    target: str,
    version: str,
    stage_dir: Path,
    archive: bool,
    stub_path: Path | None = None,
) -> Path:
    xu_bin = find_xu_compiler()
    env = xu_build_env()
    setup_exe = (out_dir / windows_installer_name(version, target)).resolve()
    cmd = [
        xu_bin, "setup", "pack", str((ROOT / "setup.xun").resolve()),
        "--version", version,
        "--target", target,
        "--format", "exe",
        "--source", str(stage_dir.resolve()),
        "--icon", str((ROOT / "brand" / "icon.png").resolve()),
        "--license", str((ROOT / "LICENSE").resolve()),
        "--path-dir", "",
        "--bin", "XuBox.exe",
        "--bin", "xubox-cli.exe",
        "-o", str(setup_exe),
    ]
    if stub_path is not None:
        cmd.extend(["--stub", str(stub_path.resolve())])
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    verify_pe_xupack_installer(setup_exe, target, xu_bin, env)
    if archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", setup_exe)
    print(f"PASS: created Windows XUPACK02 installer {setup_exe.name}")
    return setup_exe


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


def _write_ar_archive(out_path: Path, members: list[tuple[str, bytes]]) -> None:
    chunks = [b"!<arch>\n"]
    for name, data in members:
        header = f"{name:<16}{0:<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n".encode("ascii")
        chunks.append(header)
        chunks.append(data)
        if len(data) % 2 == 1:
            chunks.append(b"\n")
    out_path.write_bytes(b"".join(chunks))


def _tar_gz_root_dir(src_dir: Path, skip_top: set[str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tf:
        for p in sorted(src_dir.rglob("*")):
            rel = p.relative_to(src_dir)
            if skip_top and rel.parts[0] in skip_top:
                continue
            arc = "./" + rel.as_posix()
            st = p.lstat()
            ti = tarfile.TarInfo(name=arc)
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = 0
            if p.is_symlink():
                ti.type = tarfile.SYMTYPE
                ti.linkname = os.readlink(p)
                ti.mode = 0o777
                tf.addfile(ti)
            elif p.is_dir():
                ti.type = tarfile.DIRTYPE
                ti.mode = 0o755
                tf.addfile(ti)
            elif p.is_file():
                data = p.read_bytes()
                ti.type = tarfile.REGTYPE
                ti.size = len(data)
                ti.mode = 0o755 if (st.st_mode & 0o111) else 0o644
                tf.addfile(ti, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as gz:
        gz.write(buf.getvalue())
    return out.getvalue()


def _populate_linux_fhs(stage_dir: Path, pkg_root: Path, include_desktop: bool) -> None:
    if pkg_root.exists():
        shutil.rmtree(pkg_root)
    lib_dir = pkg_root / "usr/lib/xubox"
    usr_bin = pkg_root / "usr/bin"
    doc_dir = pkg_root / "usr/share/doc/xubox"
    for d in (lib_dir, usr_bin, doc_dir):
        d.mkdir(parents=True, exist_ok=True)
    dst_cli = lib_dir / "xubox"
    shutil.copy2(stage_dir / "xubox", dst_cli)
    dst_cli.chmod(0o755)
    (usr_bin / "xubox").symlink_to("../lib/xubox/xubox")
    if (stage_dir / "config.xun").is_file():
        shutil.copy2(stage_dir / "config.xun", lib_dir / "config.xun")
    if (stage_dir / "examples").is_dir():
        shutil.copytree(stage_dir / "examples", lib_dir / "examples")
    for doc in ("LICENSE", "README.md", "README.zh-CN.md", "REFERENCES.md"):
        p = ROOT / doc
        if p.is_file():
            shutil.copy2(p, doc_dir / doc)
    if include_desktop and (stage_dir / "xubox-desktop").is_file():
        dst_app = lib_dir / "xubox-desktop"
        shutil.copy2(stage_dir / "xubox-desktop", dst_app)
        dst_app.chmod(0o755)
        (usr_bin / "xubox-desktop").symlink_to("../lib/xubox/xubox-desktop")
        apps_dir = pkg_root / "usr/share/applications"
        icon_svg_dir = pkg_root / "usr/share/icons/hicolor/scalable/apps"
        icon_png_dir = pkg_root / "usr/share/icons/hicolor/256x256/apps"
        for d in (apps_dir, icon_svg_dir, icon_png_dir):
            d.mkdir(parents=True, exist_ok=True)
        svg = ROOT / "site/assets/xubox_mark.svg"
        if svg.is_file():
            shutil.copy2(svg, icon_svg_dir / "org.xulang.xubox.svg")
        png = ROOT / "brand/icon.png"
        if png.is_file():
            shutil.copy2(png, icon_png_dir / "org.xulang.xubox.png")
        desktop = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=XuBox\n"
            "GenericName=Container Engine\n"
            "Comment=Pure-Xu Cross-Platform Container Engine & Desktop Workbench\n"
            "Exec=/usr/bin/xubox-desktop\n"
            "Icon=org.xulang.xubox\n"
            "Terminal=false\n"
            "Categories=Development;System;\n"
        )
        (apps_dir / "org.xulang.xubox.desktop").write_text(desktop, encoding="utf-8")


def build_linux_installer(
    out_dir: Path,
    target: str,
    version: str,
    stage_dir: Path,
    archive: bool,
    include_desktop: bool,
) -> Path:
    xu_bin = find_xu_compiler()
    env = xu_build_env()
    setup_bin = (out_dir / linux_installer_name(version, target)).resolve()
    with tempfile.TemporaryDirectory(prefix="xubox-linux-setup-") as tmp:
        payload_dir = Path(tmp) / "payload"
        shutil.copytree(stage_dir, payload_dir, ignore=shutil.ignore_patterns("xubox.desktop"))
        cmd = [
            xu_bin, "setup", "pack", str((ROOT / "setup.xun").resolve()),
            "--version", version,
            "--target", target,
            "--format", "bin",
            "--source", str(payload_dir.resolve()),
            "--icon", str((ROOT / "brand/icon.png").resolve()),
            "--license", str((ROOT / "LICENSE").resolve()),
            "--path-dir", "",
        ]
        if include_desktop and (payload_dir / "xubox-desktop").is_file():
            cmd.extend(["--bin", "xubox-desktop", "--bin", "xubox"])
        else:
            cmd.extend(["--bin", "xubox"])
        cmd.extend(["-o", str(setup_bin)])
        subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    setup_bin.chmod(0o755)
    res = subprocess.run(
        [xu_bin, "setup", "inspect", str(setup_bin), "--verify", "--json"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise SystemExit(
            f"xu setup inspect --verify failed (rc={res.returncode}) for {setup_bin}:\n"
            f"{res.stdout}\n{res.stderr}"
        )
    stdout = res.stdout.strip()
    if stdout.startswith("{"):
        info = json.loads(stdout)
        verify_msg = str(info.get("verify", ""))
        if not verify_msg.startswith("OK"):
            raise SystemExit(f"xu setup inspect verification failed for {setup_bin}: {verify_msg!r}")
    if archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", setup_bin)
    print(f"PASS: created Linux installer {setup_bin.name}")
    return setup_bin


def build_deb(
    out_dir: Path,
    target: str,
    version: str,
    stage_dir: Path,
    archive: bool,
    include_desktop: bool,
) -> Path:
    deb_arch, _ = LINUX_ARCH_MAP[target]
    deb_path = out_dir / linux_deb_name(version, target)
    with tempfile.TemporaryDirectory(prefix="xubox-deb-") as tmp:
        pkg_root = Path(tmp) / "pkg"
        _populate_linux_fhs(stage_dir, pkg_root, include_desktop=include_desktop)
        total_bytes = sum(p.stat().st_size for p in pkg_root.rglob("*") if p.is_file() and not p.is_symlink())
        installed_kb = max(1, (total_bytes + 1023) // 1024)
        debian_dir = pkg_root / "DEBIAN"
        debian_dir.mkdir(parents=True, exist_ok=True)
        control = (
            "Package: xubox\n"
            f"Version: {version}\n"
            "Section: utils\n"
            "Priority: optional\n"
            f"Architecture: {deb_arch}\n"
            f"Installed-Size: {installed_kb}\n"
            "Maintainer: Xu Language Project <nouoxu@gmail.com>\n"
            "Homepage: https://xubox.xulang.org\n"
            "Description: Pure-Xu Cross-Platform Container Engine & Desktop Workbench\n"
            " Zero-GC, single-binary container runtime, OCI image tooling,\n"
            " micro-VM engine, and optional Desktop Workbench written in pure Xu.\n"
        )
        (debian_dir / "control").write_text(control, encoding="utf-8")
        if shutil.which("dpkg-deb"):
            subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(pkg_root), str(deb_path)], check=True)
        else:
            ctrl_tgz = _tar_gz_root_dir(debian_dir)
            data_tgz = _tar_gz_root_dir(pkg_root, skip_top={"DEBIAN"})
            _write_ar_archive(
                deb_path,
                [
                    ("debian-binary", b"2.0\n"),
                    ("control.tar.gz", ctrl_tgz),
                    ("data.tar.gz", data_tgz),
                ],
            )
    if archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", deb_path)
    print(f"PASS: created Debian package {deb_path.name}")
    return deb_path


def build_rpm(
    out_dir: Path,
    target: str,
    version: str,
    stage_dir: Path,
    archive: bool,
    include_desktop: bool,
) -> Path:
    if not shutil.which("rpmbuild"):
        raise SystemExit("rpmbuild not found; install rpm package first")
    _, rpm_arch = LINUX_ARCH_MAP[target]
    rpm_path = out_dir / linux_rpm_name(version, target)
    with tempfile.TemporaryDirectory(prefix="xubox-rpm-") as tmp:
        topdir = Path(tmp) / "rpmbuild"
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (topdir / sub).mkdir(parents=True, exist_ok=True)
        pkg_root = topdir / "SOURCES/root"
        _populate_linux_fhs(stage_dir, pkg_root, include_desktop=include_desktop)
        file_lines = [
            "/" + p.relative_to(pkg_root).as_posix()
            for p in sorted(pkg_root.rglob("*"))
            if p.is_file() or p.is_symlink()
        ]
        dir_lines = ["%dir /usr/lib/xubox", "%dir /usr/share/doc/xubox"]
        if (pkg_root / "usr/lib/xubox/examples").is_dir():
            dir_lines.append("%dir /usr/lib/xubox/examples")
        spec_lines = [
            "%global debug_package %{nil}",
            "%define __os_install_post %{nil}",
            "%define _binaries_in_noarch_packages_terminate_build 0",
            "AutoReqProv: no",
            "Name: xubox",
            f"Version: {version}",
            "Release: 1",
            "Summary: Pure-Xu Cross-Platform Container Engine & Desktop Workbench",
            "License: MIT",
            "URL: https://xubox.xulang.org",
            "",
            "%description",
            "Zero-GC, single-binary container runtime, OCI image tooling,",
            "micro-VM engine, and optional Desktop Workbench written in pure Xu.",
            "",
            "%install",
            f"cp -a {pkg_root}/. %{{buildroot}}/",
            "",
            "%files",
            *dir_lines,
            *file_lines,
        ]
        spec_path = topdir / "SPECS/xubox.spec"
        spec_path.write_text("\n".join(spec_lines) + "\n", encoding="utf-8")
        subprocess.run(
            ["rpmbuild", "--define", f"_topdir {topdir}", "--target", f"{rpm_arch}-linux", "-bb", str(spec_path)],
            check=True,
        )
        built = sorted((topdir / "RPMS").rglob("*.rpm"))
        if not built:
            raise SystemExit("rpmbuild produced no .rpm output")
        shutil.copy2(built[0], rpm_path)
    if archive:
        write_sha256_entry(out_dir / "SHA256SUMS.txt", rpm_path)
    print(f"PASS: created RPM package {rpm_path.name}")
    return rpm_path


def package_cli(
    out_dir: Path,
    target: str,
    version: str,
    cli_bin: Path,
    guest_bin: Path | None,
    archive: bool,
    linux_installer: bool = False,
    deb: bool = False,
    rpm: bool = False,
) -> None:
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
    if linux_installer:
        build_linux_installer(out_dir, target, version, stage, archive, include_desktop=False)
    if deb:
        build_deb(out_dir, target, version, stage, archive, include_desktop=False)
    if rpm:
        build_rpm(out_dir, target, version, stage, archive, include_desktop=False)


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
    windows_installer: bool = False,
    stub_path: Path | None = None,
    linux_installer: bool = False,
    deb: bool = False,
    rpm: bool = False,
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
        if archive and platform.system() == "Darwin" and shutil.which("hdiutil"):
            sums_file = out_dir / "SHA256SUMS.txt"
            with tempfile.TemporaryDirectory(prefix="xubox-dmg-stage-") as tmp:
                dmg_stage = Path(tmp) / "dmg"
                dmg_stage.mkdir(parents=True, exist_ok=True)
                shutil.copytree(stage_app, dmg_stage / "XuBox.app", symlinks=True)
                (dmg_stage / "Applications").symlink_to("/Applications")
                dmg_out = out_dir / macos_dmg_name(version, target)
                if dmg_out.exists():
                    dmg_out.unlink()
                subprocess.run(
                    [
                        "hdiutil", "create",
                        "-volname", "XuBox",
                        "-srcfolder", str(dmg_stage),
                        "-ov", "-format", "UDZO",
                        str(dmg_out),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                write_sha256_entry(sums_file, dmg_out)
                print(f"PASS: created macOS disk image {dmg_out.name}")
        if archive and platform.system() == "Darwin" and shutil.which("pkgbuild"):
            sums_file = out_dir / "SHA256SUMS.txt"
            pkg_out = out_dir / macos_pkg_name(version, target)
            if pkg_out.exists():
                pkg_out.unlink()
            subprocess.run(
                [
                    "pkgbuild",
                    "--component", str(stage_app),
                    "--install-location", "/Applications",
                    "--identifier", "org.xulang.XuBox",
                    "--version", version,
                    str(pkg_out),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            write_sha256_entry(sums_file, pkg_out)
            print(f"PASS: created macOS installer package {pkg_out.name}")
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
        if linux_installer:
            build_linux_installer(out_dir, target, version, stage, archive, include_desktop=True)
        if deb:
            build_deb(out_dir, target, version, stage, archive, include_desktop=True)
        if rpm:
            build_rpm(out_dir, target, version, stage, archive, include_desktop=True)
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
    icon_ico = ROOT / "brand" / "XuBox.ico"
    if icon_ico.is_file():
        shutil.copy2(icon_ico, stage / "XuBox.ico")
    if archive:
        make_archive(out_dir, stage, desktop_archive_name(version, target))
    if windows_installer:
        build_windows_installer(out_dir, target, version, stage, archive, stub_path=stub_path)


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
        if p.name.endswith((".tar.gz", ".zip", ".dmg", ".pkg", ".deb", ".rpm", "-setup.exe", "-setup")):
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
        if t.startswith("linux-"):
            expected.append((f"{TARGET_LABELS[t]} Setup Installer", linux_installer_name(version, t)))
            expected.append((f"{TARGET_LABELS[t]} Debian Package", linux_deb_name(version, t)))
            expected.append((f"{TARGET_LABELS[t]} RPM Package", linux_rpm_name(version, t)))
    for t in DESKTOP_TARGETS:
        expected.append((f"{TARGET_LABELS[t]} Desktop", desktop_archive_name(version, t)))
        if t.startswith("macos-"):
            expected.append((f"{TARGET_LABELS[t]} Disk Image", macos_dmg_name(version, t)))
            expected.append((f"{TARGET_LABELS[t]} Installer Package", macos_pkg_name(version, t)))
        if t.startswith("windows-"):
            expected.append((f"{TARGET_LABELS[t]} Setup Installer", windows_installer_name(version, t)))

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
    parser.add_argument("--archive", action="store_true", help="Create .tar.gz / .zip / .dmg / .pkg artifacts and SHA256SUMS.txt")
    parser.add_argument("--windows-installer", action="store_true", help="Build Windows XUPACK02 single-file setup.exe via xu setup pack")
    parser.add_argument("--linux-installer", action="store_true", help="Build single-file Linux XUPACK02 setup installer via xu setup pack")
    parser.add_argument("--deb", action="store_true", help="Build Linux Debian (.deb) package")
    parser.add_argument("--rpm", action="store_true", help="Build Linux RPM (.rpm) package")
    parser.add_argument("--linux-packages", action="store_true", help="Build Linux setup installer, .deb, and .rpm")
    parser.add_argument("--stub", type=Path, default=None, help="Optional xu-setup-stub binary path for --windows-installer")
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

    linux_installer = args.linux_installer or args.linux_packages
    deb = args.deb or args.linux_packages
    rpm = args.rpm or args.linux_packages
    if (linux_installer or deb or rpm) and not target.startswith("linux-"):
        raise SystemExit("--linux-installer/--deb/--rpm/--linux-packages require a linux-* target")

    if args.cli:
        if cli_bin is None:
            cli_bin = resolve_default_cli(target)
        package_cli(
            out_dir,
            target,
            version,
            cli_bin,
            guest_bin,
            args.archive,
            linux_installer=linux_installer if not args.desktop else False,
            deb=deb if not args.desktop else False,
            rpm=rpm if not args.desktop else False,
        )
    if args.desktop:
        dpath = args.desktop_path.resolve() if args.desktop_path else resolve_default_desktop(target)
        package_desktop(
            out_dir,
            target,
            version,
            dpath,
            cli_bin,
            guest_bin,
            args.archive,
            windows_installer=args.windows_installer,
            stub_path=args.stub.resolve() if args.stub else None,
            linux_installer=linux_installer,
            deb=deb,
            rpm=rpm,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
