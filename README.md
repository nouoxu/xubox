# XuBox

English | [简体中文](README.zh-CN.md) | [Website](https://xubox.xulang.org)

**Lightweight, all-in-one container & multi-service app manager with a clean desktop interface for macOS, Linux, and Windows.**

XuBox lets you pull, build, run, and manage Docker/OCI containers and multi-node deployments — with **no extra VM suites to install** (no QEMU, no WSL setup), saving disk space, memory, and startup time.

> Academic papers, protocols, and standards acknowledgments: see [REFERENCES.md](REFERENCES.md).

## What It's For & Key Benefits

- **Ready in one download — no heavy setup**: Works out of the box on macOS, Windows, and Linux as a single lightweight app with a built-in container environment. No Docker Desktop bloat, QEMU, or WSL setup required.
- **Friendly native desktop app**: Clean desktop workbench (`XuBox.app`, `XuBox.exe`, Linux desktop) with search & filters, quick container creation, live logs, config viewer, interactive terminal, and hot-switchable languages (`auto`, `zh-CN`, `zh-TW`, `en-US`, `ja-JP`).
- **Compatible with the images you already use**: Pull and push straight from Docker Hub, GHCR, and private registries, build images from simple config files, and launch multi-container stacks (`compose.xun` / `docker-compose.yml`).
- **Easy, readable configs that stay safe**: Keep engine defaults, single containers, and Compose stacks in clear plain-text `.xun` files stored right on your computer so settings survive restarts.
- **Built-in image safety & private secrets**: Verify image signatures before running, protect cluster secrets both on disk and over the network, and avoid accidental resource leaks.
- **Scales from one laptop to a cluster**: Deploy multi-node services with rolling updates, health checks, built-in load balancing, and automatic failover from the very same tool.
- **Works with existing Docker tools**: Exposes a Docker-compatible REST API and live health/metrics endpoints so existing scripts and dashboards keep working.

## Project Structure

```text
main.xu                 # Single-binary entry dispatcher (__shim, __vmm, __proxy, UI, selftest, CLI)
config.xun              # Default XUN config template (mirrors, VM, proxy, containers defaults)
examples/               # Declarative config templates (container.xun, compose.xun, Boxfile.xun, cluster.xun)
internal/
  core/                 # Types, @obligation StoreLock/SemPermit, XUN parsers, security policy, JSON codec, OS helpers
  oci/                  # Content-addressable blobs, tar/whiteout layers, save/load, PQ sign, Registry v2
  vmm/                  # Pure-Xu micro-VMM: FDT v17/zboot/bzImage, UART, VirtIO-MMIO, ext2, 9P, NAT, HVF/WHPX/KVM
  runtime/              # Linux FFI, MountObligation, cgroups v2, net ioctl, container/container_exec, build, compose
  cluster/              # Pure-Xu K8s-style orchestrator: manifests, Raft, ML-KEM-768, scheduler, L4 LB, reconciler
  daemon/               # Modular REST API (server, api_system/images/containers/cluster), engine_client facade, VM & proxy
  updater/              # Pure-Xu self-updater (discovery, install — retry, SHA-256 verify, atomic swap/rollback)
  cli/                  # Modular CLI subcommands (cli, container_cmd, image_cmd, cluster_cmd, update_cmd, scaffold_cmd)
  desktop/              # Native zero-WebView workbench (helpers, i18n/i18n_locales, model, layout, snapshot, workers, events, app)
  selftest/             # Modular test suite (selftest, test_core_oci, test_vmm_daemon, test_cluster_ha, test_updater_ui)
```

> Strict acyclic layered package DAG enforced by `scripts/check_version.py`: `core` → `oci`, `vmm` → `runtime` → `cluster` → `daemon` → `updater` → `cli`, `desktop` → `selftest` → `main.xu`.

## Build & Test

```sh
make check              # Static type, borrow, and @obligation check
make linux              # Cross-compile dist/xubox-linux-arm64 & dist/xubox-linux-x64
make build              # Build Linux guests + host ./xubox CLI
make app                # Package macOS ./XuBox.app (native Draw-only GUI + bundled guest)
make win                # Cross-compile Windows CLI (x64/arm64) + native dist/XuBox.exe
make macos-universal-cli # Cross-compile dist/xubox-macos-arm64 & dist/xubox-macos-x64
make package            # Package host CLI + Desktop archive with SHA256SUMS.txt
make all                # Run check + build + app + win + macos-universal-cli
make test               # Run offline end-to-end selftest (including hostless GUI test)
make test-vm            # Boot real Alpine Linux micro-VM & verify end-to-end container flow
```

## CI & Multi-Platform Artifacts

GitHub Actions (`.github/workflows/ci.yml` and `.github/workflows/release.yml`) cross-checks 8 targets, runs native `selftest` on macOS, Linux, and Windows, and builds & packages both CLI and native zero-WebView Desktop artifacts with `SHA256SUMS.txt`:

- **CLI**: `macos-arm64`, `macos-x64`, `linux-x64`, `linux-arm64`, `linux-riscv64`, `linux-loongarch64`, `windows-x64`, `windows-arm64`
- **Desktop**: `macos-arm64` (`XuBox.app`), `macos-x64` (`XuBox.app`), `linux-x64` (`xubox-desktop`), `linux-arm64` (`xubox-desktop`), `windows-x64` (`XuBox.exe`), `windows-arm64` (`XuBox.exe`)

## Quick Start

```sh
# macOS / Windows: initialize & start the Linux micro-VM (also auto-starts on run/pull)
./xubox machine init
./xubox machine start

# Check engine health, config & inventory, or scaffold a starter .xun template
./xubox doctor
./xubox init container

# Run a container from a declarative XUN config file & restart by name
./xubox run -d --config examples/container.xun
./xubox ps
./xubox restart xubox-nginx
./xubox inspect xubox-nginx
./xubox logs xubox-nginx
./xubox exec xubox-nginx nginx -v

# Pull, sign, verify, and run an ad-hoc container
./xubox pull alpine:latest
./xubox sign alpine:latest
./xubox verify alpine:latest
./xubox run --rm --hostname xubox-demo --memory 64m alpine:latest sh -c "uname -s && hostname"

# Build & Compose with XUN configs
./xubox build -f examples/Boxfile.xun -t myapp:dev .
./xubox up -f examples/compose.xun

# Pure-Xu K8s-style cluster orchestration (single-node or multi-node)
./xubox apply -f examples/cluster.xun
./xubox get all
./xubox scale web 4
./xubox describe web
./xubox cluster init --name dev-cluster
# On another node:
# ./xubox cluster join http://<LEADER_IP>:23750 --token <JOIN_TOKEN> --advertise http://<WORKER_IP>:23750

# Launch native Desktop App (macOS)
open ./XuBox.app
```

## Configuration (`config.xun`, `container.xun`, `compose.xun`)

1. **Global engine & container defaults (`config.xun`)** — seeded on first run from [config.xun](config.xun) to `~/.xubox/config.xun` (macOS), `~/.local/share/xubox/config.xun` or `/var/lib/xubox/config.xun` (Linux), or `%LOCALAPPDATA%\XuBox\config.xun` (Windows):

```xun
api_port: !i 23750
language: auto    # auto | zh-CN | zh-TW | en-US | ja-JP
registry_mirrors:
  - https://docker.1ms.run
  - https://docker.m.daocloud.io
alpine_mirrors:
  - https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.23/releases/
  - https://mirrors.aliyun.com/alpine/v3.23/releases/
  - https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/
proxy:
vm_cpus: !i 2
vm_memory_mb: !i 1024
vm_disk_gb: !i 20
default_network: bridge
auto_start_vm: !b true
default_registry_user:
containers:
  default_host_ip: 0.0.0.0
  dns: []
  default_memory:
  default_cpus:
  default_pids_limit: !i 0
  default_restart: "no"
  log_max_size: !sz 10MiB
```

Manage `config.xun` directly via CLI (automatically synced to the running micro-VM) or in the Desktop App's **引擎设置** tab:

```sh
./xubox config show
./xubox config path
./xubox config init --force
./xubox config set default_host_ip 0.0.0.0
./xubox config set containers.default_memory 256MiB
./xubox config set containers.dns "223.5.5.5,1.1.1.1"
./xubox config set containers.log_max_size 20MiB
./xubox config set-mirrors "https://mirror1.example.com,https://mirror2.example.com"
./xubox config add-mirror https://mirror3.example.com
./xubox config clear-mirrors
```

2. **Declarative single-container config ([examples/container.xun](examples/container.xun))**:

```sh
./xubox run -d --config examples/container.xun
```

3. **Per-container persisted configs (`containers/<id>/config.xun` & `state.xun`)**:

```sh
./xubox inspect xubox-nginx           # Print config.xun & state.xun
./xubox inspect --path xubox-nginx    # Print host config.xun path
./xubox inspect --json xubox-nginx    # Print Docker-compatible summary JSON
```

4. **Multi-container Compose ([examples/compose.xun](examples/compose.xun)) & Image build ([examples/Boxfile.xun](examples/Boxfile.xun))**:

```sh
./xubox up -f examples/compose.xun
./xubox down -f examples/compose.xun
./xubox build -f examples/Boxfile.xun -t myweb:dev .
```

## Security & Anti-Privilege-Escalation

XuBox enforces 5 pure-Xu defense rings by default (inspect anytime with `./xubox security`):

1. **Linux Kernel Hardening (`internal/runtime/security.xu`, `internal/runtime/container.xu`)**: Drops ambient & Bounding Set escalation capabilities down to the 14-cap OCI default mask (`0xa80425fb`, `0x0` for non-root UIDs), enforces `PR_SET_NO_NEW_PRIVS`, installs a pure-Xu Seccomp-BPF filter verifying `AUDIT_ARCH_*` and denying 46 (x64) / 43 (arm64) escalation syscalls (`mount`, `pivot_root`, `init_module`, `kexec_load`, `bpf`, `ptrace`, `io_uring_*`, `personality`, `kcmp`, `fanotify_init`, etc.), runs `setsid()` (`TIOCSTI`) and unconditional `PR_SET_DUMPABLE=0` (`CVE-2019-5736`), closes leaked FDs before `chroot`/`chdir` and neutralizes `/proc*`/`/sys*` `WORKDIR` (`CVE-2024-21626`), verifies non-symlink mountpoints and `S_IFCHR` `/dev/null` (`CVE-2025-31133`, `CVE-2025-52565`), masks `/proc` & `/sys` paths, sets `nosuid,nodev` on overlay/bind mounts, applies a default `pids.max` ceiling (`4096`), and enforces the same hardening inside `xubox exec`.
2. **Symlink-Confined Extraction, Digests & Builds (`internal/core/security_policy.xu`, `internal/oci/`, `internal/runtime/builder.xu`)**: `secure_join_rootfs` clamps `..` and evaluates absolute symlinks relative to the container rootfs (40-hop ELOOP protection); OCI tar strips setuid/setgid (`mode & 0x1ff`, `CVE-2023-0386`), blocks `TYPE_CHAR`/`TYPE_BLOCK`/`TYPE_FIFO` device nodes, and caps uncompressed layers at `512 MiB` / `100000` entries; strict ASCII hex digest checks block `CVE-2024-3727` traversal; `xubox build` blocks `COPY`/`ADD` source & symlink escapes (`CVE-2024-23651/23652`) and runs `RUN` steps on `bridge` network.
3. **Default-Deny Engine & Cluster Policy (`config.xun` `security:`, `internal/cluster/`)**: Blocks `--privileged`, `--network host`, `seccomp=unconfined`, disabling `no-new-privileges`, high-risk `--cap-add` (`SYS_ADMIN`, `SYS_MODULE`, `BPF`, etc.), traversal identifiers in cluster manifests/`agent/run`, and sensitive host bind mounts (`/`, `/etc`, `/proc`, `/sys`, `/dev`, `docker.sock`, `.ssh`, `.gnupg`, `.aws`, `.kube`, `.xubox`, `Keychains`).
4. **VirtIO-9P & SLIRP NAT Confinement (`internal/vmm/virtio_9p.xu`, `internal/vmm/net_nat.xu`)**: Enforces separator-boundary root checks, 16-hop symlink chain validation (`P9_EPERM`), credential dir ACLs (`P9_EACCES`), and blocks guest/container outbound traffic to `127.0.0.0/8`, `169.254.0.0/16` Cloud IMDS, and `10.0.2.2` privileged/API/DB ports.
5. **Daemon API Token Auth & Tunnel Hardening (`internal/daemon/`)**: Auto-generates a 256-bit per-VM `machine/vm.token` (`0600`) with constant-time `X-XuBox-Token` verification (in-VM daemon bound to `10.0.2.15:23750`, defeating `CVE-2025-9074`), locks `/xubox/v1/tunnel` to registered container IPs and published/service ports (HTTP `403` SSRF protection), sets Unix sockets to `0600`, supports `security.api_token` / `XUBOX_API_TOKEN`, enforces `15s` request timeouts & `256`-conn API / `2048`-conn proxy semaphores, and refuses unauthenticated non-loopback `xubox serve --listen` unless `--allow-remote` is passed.
6. **High-Availability & Concurrency Hardening**: Retrying `@obligation StoreLock`, random-suffixed atomic writes, `0600` PQ keys verifying every layer blob on disk, `4 MiB` / `256`-queue VirtIO-MMIO bounds, collision-free `/16` IPAM, supervised `restart_policy` with backoff + VM auto-resume, live disk `log_max_bytes` rotation, canary-safe rolling updates, TCP `SHUT_WR` half-close & full-write loops, and `least-conn`/`round-robin`/`random` L4 LB with `3s` passive circuit-breaking.

```sh
./xubox security
./xubox run --rm --read-only --cap-drop ALL -u 65534:65534 alpine:latest id
```

## License

MIT License — see [LICENSE](LICENSE).
