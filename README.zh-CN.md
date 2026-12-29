# XuBox

[English](README.md) | 简体中文 | [官网](https://xubox.xulang.org/zh/)

**使用纯 Xu 语言编写的零 GC、单二进制、跨平台容器引擎与原生桌面端。**

XuBox 是一个兼容 Docker/OCI 标准的容器引擎，基于 [Xu](https://xulang.org) 语言（`v0.21.3+`）构建，面向 **macOS**、**Linux** 与 **Windows**，并提供零 WebView 的原生桌面应用（`XuBox.app`、`XuBox.exe` 及 Linux 桌面端）。

> 学术论文、协议与技术标准致谢：请参阅 [REFERENCES.md](REFERENCES.md)。

## 核心特性

- **单二进制纯 Xu 架构（零 GC、零 QEMU、零第三方子进程）**：Xu 启动阶段严格单线程（`G_MT_ACTIVE == 0`），使 `xubox __shim` 能够在纯 Xu 中直接调用 Linux namespace / `pivot_root` / `ioctl` 系统调用；macOS 与 Windows 运行内置的纯 Xu 硬件加速 micro-VMM（`xubox __vmm`），不依赖外部二进制（无 QEMU、无 `wsl.exe`、无 `nsenter`、无 `ip`）。
- **编译期资源安全（`@obligation`）与纯 Xu 原生并发**：文件锁（`StoreLock`）、挂载租约（`MountObligation`）与加权信号量许可（`SemPermit`）必须在每条控制流路径上显式释放、提交或回滚（`XU024`）。深度利用 `xu.scope` + `split_mut`（`$&[$]int`）无锁 4 路并行校验 OCI 层 SHA-256、基于 `#sync/singleflight` 的 `OciFlightGroup` 拉取/解压请求合并、`#rate` 令牌桶认证限流（`HTTP 429`）以及实时 Prometheus/JSON `/metrics`。
- **路线 A 跨平台执行架构**：
  - **Linux**：原生内核隔离（`__shim` -> fork PID 1、namespace、OverlayFS 与 CoW 回退、`pivot_root`、cgroups v2 含 `io.max` `--io-read-bps`/`--io-write-bps`、纯 Xu `ioctl` 网桥/回环配置、内置容器 DNS、M:N TCP 端口转发）。
  - **macOS**：内置纯 Xu ARM64 micro-VMM（`Hypervisor.framework` `hv_vcpu_run` + 硬件 `GICv3`、纯 Xu FDT v17 构建器、16550A UART、5 个 VirtIO-MMIO v2 设备含由**纯 Xu 稀疏 `ext2` 格式化器**生成的持久化可读写磁盘 `machine/disk.raw` `/dev/vdb`、9P2000.L、Net、RNG、用户态 ARP/ICMP/UDP-DNS/TCP-NAT、HTTP `101` TCP 端口隧道以及纯 Xu `070701` `cpio.gz` initramfs 叠加层）。
  - **Windows**：内置纯 Xu `WinHvPlatform.dll`（WHPX）VMM 后端架构，直接加载 64 位 `bzImage` 并复用同一套纯 Xu VirtIO-MMIO / 9P / NAT 协议栈。
- **三层 XUN 配置与宿主机持久化**：
  - 全局引擎与容器默认策略位于 `config.xun`（`registry_mirrors`、`alpine_mirrors`、VM 配置与 `containers:` 默认项）。
  - 支持声明式单容器配置（`container.xun`，通过 `xubox run -c`）、镜像构建（`Boxfile.xun`）与多容器编排（`compose.xun` / `docker-compose.yml`）。
  - 每个容器的 `containers/<id>/config.xun` 与 `state.xun` 直接持久化在宿主机文件系统中（跨 micro-VM 重启保留），可通过 `xubox inspect` 或桌面端检查器查看。
- **OCI Registry v1.1 + 多阶段构建 + Compose**：
  - 直连 Docker Hub、GHCR 与私有仓库拉取/推送（Bearer 鉴权、跨主机重定向脱敏、多架构 Manifest Index、`xu.scope` 并发 Blob 下载、SHA-256 校验、PAX tar + GZIP/ZSTD + `.wh.*` whiteout 处理）。
- **混合后量子镜像签名（`Ed25519 + ML-DSA-65`）与 Secret 后量子加密（`ML-KEM-768 + ChaCha20-Poly1305`）**：使用 RFC 8032 Ed25519 与 NIST FIPS 204 ML-DSA-65 对 OCI Manifest 进行签名与验签（`xubox sign` / `xubox verify`）。集群 `Secret` 落盘使用 `ChaCha20-Poly1305 + BLAKE3` 带 AAD 绑定加密（`xubox-enc:v1:`），状态接口自动脱敏，Leader 下发至 Worker 时使用 `ML-KEM-768` 后量子信封加密（`xubox-pq1:`）。
- **纯 Xu 类 Kubernetes 集群编排与 Raft 高可用**：声明式 `.xun` 集群清单（`configs`、`secrets`、`deployments`、`services`、`probe`），期望状态协调循环支持金丝雀安全滚动更新、就绪探针（`http`/`tcp`/`exec`）、Pod-IP 别名网络、内置 M:N L4 `least-conn`/`round-robin`/`random` Service 负载均衡与 `3s` 被动熔断，以及纯 Xu Raft-lite 控制面多节点共识与自动选主（`xubox cluster init --peers url1,url2`）。
- **Docker 兼容 REST API（`xubox serve`）**：提供 `/_ping`、`/metrics`（Prometheus）、`/xubox/v1/metrics`（JSON）、`/version`、`/info`、`/images/*`、`/containers/*`、`/networks`、`/volumes`，以及 `/xubox/v1/*` 结构化 RPC（含配置/容器同步、inspect、Raft 共识 RPC 与集群控制面/节点路由）和 `/xubox/v1/tunnel` 原始 TCP 升级隧道。
- **原生零 WebView 桌面工作台 GUI**：基于 Xu `#ui` + `#ui/draw` + `#ui/widgets`（`--desktop --no-webview`）构建的 Ocean-Slate 左侧边栏工作台，支持实时搜索过滤、矢量图标、可折叠快捷创建、`.xun` 配置启动、多行日志/配置/Exec 控制台、容器默认策略设置，以及实时热切换多语言界面（`auto`、`zh-CN`、`zh-TW`、`en-US`、`ja-JP`）。

## 项目结构

```text
main.xu                 # 单二进制入口分发（__shim、__vmm、__proxy、UI、selftest、CLI）
config.xun              # 默认 XUN 配置模板（镜像源、VM、代理、容器默认策略）
examples/               # 声明式配置模板（container.xun、compose.xun、Boxfile.xun、cluster.xun）
internal/
  core/                 # 核心类型、@obligation StoreLock/SemPermit、XUN 解析、安全策略、JSON 编解码与系统辅助
  oci/                  # 内容寻址 Blob、tar/whiteout 层、save/load、后量子签名、Registry v2
  vmm/                  # 纯 Xu micro-VMM：FDT v17/zboot/bzImage、UART、VirtIO-MMIO、ext2、9P、NAT、HVF/WHPX/KVM
  runtime/              # Linux FFI、MountObligation、cgroups v2、ioctl 网络、container/container_exec、构建、Compose
  cluster/              # 纯 Xu 类 K8s 编排器：清单、Raft、ML-KEM-768、调度器、L4 LB、期望状态协调器
  daemon/               # 模块化 REST API（server、api_system/images/containers/cluster）、engine_client 统一门面、VM 与代理
  updater/              # 纯 Xu 自更新器（discovery、install — 重试、SHA-256 校验、安全解包、原子替换与回滚）
  cli/                  # 模块化 CLI 子命令（cli、container_cmd、image_cmd、cluster_cmd、update_cmd、scaffold_cmd）
  desktop/              # 原生零 WebView 桌面工作台（helpers、i18n/i18n_locales、model、layout、snapshot、workers、events、app）
  selftest/             # 模块化自测套件（selftest、test_core_oci、test_vmm_daemon、test_cluster_ha、test_updater_ui）
```

> `scripts/check_version.py` 强制校验无环分层包依赖 DAG：`core` → `oci`、`vmm` → `runtime` → `cluster` → `daemon` → `updater` → `cli`、`desktop` → `selftest` → `main.xu`。

## 构建与测试

```sh
make check              # 静态类型、借用与 @obligation 检查
make linux              # 交叉编译 dist/xubox-linux-arm64 与 dist/xubox-linux-x64
make build              # 构建 Linux guest 与宿主机 ./xubox CLI
make app                # 打包 macOS ./XuBox.app（原生纯 Draw GUI + 内置 guest）
make win                # 交叉编译 Windows CLI（x64/arm64）与原生 dist/XuBox.exe
make macos-universal-cli # 交叉编译 dist/xubox-macos-arm64 与 dist/xubox-macos-x64
make package            # 打包当前平台 CLI 与桌面端压缩包并生成 SHA256SUMS.txt
make all                # 执行 check + build + app + win + macos-universal-cli
make test               # 运行离线端到端自测（含无头 GUI 测试）
make test-vm            # 启动真实 Alpine Linux micro-VM 验证完整容器流程
```

## CI 与多平台产物

GitHub Actions（`.github/workflows/ci.yml` 与 `.github/workflows/release.yml`）会自动对 8 个目标平台进行静态检查、在 macOS / Linux / Windows 原生 Runner 上运行 `selftest`，并编译打包各平台 CLI 与零 WebView 原生桌面程序（附 `SHA256SUMS.txt`）：

- **命令行（CLI）**：`macos-arm64`、`macos-x64`、`linux-x64`、`linux-arm64`、`linux-riscv64`、`linux-loongarch64`、`windows-x64`、`windows-arm64`
- **桌面端（Desktop）**：`macos-arm64`（`XuBox.app`）、`macos-x64`（`XuBox.app`）、`linux-x64`（`xubox-desktop`）、`linux-arm64`（`xubox-desktop`）、`windows-x64`（`XuBox.exe`）、`windows-arm64`（`XuBox.exe`）

## 快速开始

```sh
# macOS / Windows：初始化并启动 Linux micro-VM（run/pull 时也会自动启动）
./xubox machine init
./xubox machine start

# 一键体检引擎/配置/库存，或生成开箱即用的 .xun 模板
./xubox doctor
./xubox init container

# 从声明式 XUN 配置文件运行容器并按名称重启
./xubox run -d --config examples/container.xun
./xubox ps
./xubox restart xubox-nginx
./xubox inspect xubox-nginx
./xubox logs xubox-nginx
./xubox exec xubox-nginx nginx -v

# 拉取、签名、验签并运行临时容器
./xubox pull alpine:latest
./xubox sign alpine:latest
./xubox verify alpine:latest
./xubox run --rm --hostname xubox-demo --memory 64m alpine:latest sh -c "uname -s && hostname"

# 使用 XUN 配置构建与编排
./xubox build -f examples/Boxfile.xun -t myapp:dev .
./xubox up -f examples/compose.xun

# 纯 Xu 类 K8s 集群编排（单节点或多节点）
./xubox apply -f examples/cluster.xun
./xubox get all
./xubox scale web 4
./xubox describe web
./xubox cluster init --name dev-cluster
# 在其他节点加入：
# ./xubox cluster join http://<LEADER_IP>:23750 --token <JOIN_TOKEN> --advertise http://<WORKER_IP>:23750

# 启动原生桌面应用（macOS）
open ./XuBox.app
```

## 配置说明（`config.xun`、`container.xun`、`compose.xun`）

1. **全局引擎与容器默认策略（`config.xun`）** — 首次运行时从 [config.xun](config.xun) 初始化到 `~/.xubox/config.xun`（macOS）、`~/.local/share/xubox/config.xun` 或 `/var/lib/xubox/config.xun`（Linux）、`%LOCALAPPDATA%\XuBox\config.xun`（Windows）：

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

可通过 CLI（自动同步到运行中的 micro-VM）或桌面端 **引擎设置** 页管理 `config.xun`：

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

2. **声明式单容器配置（[examples/container.xun](examples/container.xun)）**：

```sh
./xubox run -d --config examples/container.xun
```

3. **容器级持久化配置（`containers/<id>/config.xun` 与 `state.xun`）**：

```sh
./xubox inspect xubox-nginx           # 查看 config.xun 与 state.xun
./xubox inspect --path xubox-nginx    # 打印宿主机 config.xun 路径
./xubox inspect --json xubox-nginx    # 打印 Docker 兼容摘要 JSON
```

4. **多容器 Compose（[examples/compose.xun](examples/compose.xun)）与镜像构建（[examples/Boxfile.xun](examples/Boxfile.xun)）**：

```sh
./xubox up -f examples/compose.xun
./xubox down -f examples/compose.xun
./xubox build -f examples/Boxfile.xun -t myweb:dev .
```

## 安全与防容器提权

XuBox 默认启用 5 层纯 Xu 安全防线（可随时运行 `./xubox security` 查看）：

1. **Linux 内核权限收敛（`internal/runtime/security.xu`、`internal/runtime/container.xu`）**：清空 Ambient 并从 Bounding/Effective/Permitted/Inheritable 移除高危能力，仅保留 14 项 OCI 标准非提权能力（`0xa80425fb`，非 root UID 清零为 `0x0`）；强制 `PR_SET_NO_NEW_PRIVS`；安装纯 Xu Seccomp-BPF 过滤器校验 `AUDIT_ARCH_*` 并拒绝 46（x64）/ 43（arm64）个提权系统调用（`mount`、`pivot_root`、`init_module`、`kexec_load`、`bpf`、`ptrace`、`io_uring_*`、`personality`、`kcmp`、`fanotify_init` 等）；执行 `setsid()`（防 `TIOCSTI`）与无条件 `PR_SET_DUMPABLE=0`（防 `CVE-2019-5736`）；在 `chroot`/`chdir` 前关闭泄漏 FD 并重置 `/proc*`/`/sys*` `WORKDIR`（防 `CVE-2024-21626`）；校验非符号链接挂载点与 `/dev/null` 的 `S_IFCHR` 类型（防 `CVE-2025-31133`/`CVE-2025-52565`）；遮蔽敏感 `/proc` 与 `/sys` 路径；为 overlay 与绑定挂载附加 `nosuid,nodev`；设置默认 `pids.max` 上限（`4096`），并在 `xubox exec` 中同步执行全部约束。
2. **符号链接隔离解压、摘要校验与构建防护（`internal/core/security_policy.xu`、`internal/oci/`、`internal/runtime/builder.xu`）**：`secure_join_rootfs` 将 `..` 钳制在容器 rootfs 内并把绝对符号链接按容器根解析（40 跳 ELOOP 保护）；OCI tar 解压与打包强制 `mode & 0x1ff` 剥离 setuid/setgid 位（`CVE-2023-0386`），拒绝 `TYPE_CHAR`/`TYPE_BLOCK`/`TYPE_FIFO` 设备节点，并限制解压层最大 `512 MiB` / `100000` 项；严格校验 SHA-256 十六进制摘要防 `CVE-2024-3727` 路径穿越；`xubox build` 阻止 `COPY`/`ADD` 越界与符号链接读取宿主机（`CVE-2024-23651/23652`），且 `RUN` 构建容器使用 `bridge` 网络。
3. **默认拒绝引擎与集群策略（`config.xun` `security:`、`internal/cluster/`）**：默认拦截 `--privileged`、`--network host`、`seccomp=unconfined`、关闭 `no-new-privileges`、高危 `--cap-add`（`SYS_ADMIN`、`SYS_MODULE`、`BPF` 等）、集群清单与 `agent/run` 中的路径穿越标识符，以及敏感宿主机挂载（`/`、`/etc`、`/proc`、`/sys`、`/dev`、`docker.sock`、`.ssh`、`.gnupg`、`.aws`、`.kube`、`.xubox`、`Keychains`）。
4. **VirtIO-9P 与 SLIRP NAT 隔离（`internal/vmm/virtio_9p.xu`、`internal/vmm/net_nat.xu`）**：强制分隔符边界校验、16 跳符号链接链检查（`P9_EPERM`）与凭据目录 ACL（`P9_EACCES`），并拦截容器/Guest 访问 `127.0.0.0/8`、`169.254.0.0/16` 云 IMDS 及网关 `10.0.2.2` 的特权/API/数据库端口。
5. **Daemon API 令牌鉴权与隧道加固（`internal/daemon/`）**：自动生成 256 位每 VM `machine/vm.token`（`0600`），通过常量时间 `X-XuBox-Token` 校验鉴权（VM 内守护进程绑定 `10.0.2.15:23750`，防御 `CVE-2025-9074`）；`/xubox/v1/tunnel` 仅允许已注册容器 IP 与发布/服务端口（防 SSRF，未注册目标返回 HTTP `403`）；Unix Socket 权限设为 `0600`；支持 `security.api_token` / `XUBOX_API_TOKEN`；启用 `15s` 请求超时与 `256` API / `2048` 代理并发信号量；默认拒绝未鉴权的非回环 `xubox serve --listen`（需显式 `--allow-remote`）。
6. **高可用与高并发加固**：带重试退避的 `@obligation StoreLock`、随机后缀原子写入、`0600` 后量子密钥并校验全部层 Blob 哈希、VirtIO-MMIO `4 MiB` 描述符与 `256` 队列上限、无冲突 `/16` IPAM、`restart_policy` 守护重启与 VM 重启自动恢复、磁盘 `log_max_bytes` 实时轮转、金丝雀安全滚动更新、TCP `SHUT_WR` 半关闭与完整写循环，以及支持 `least-conn`/`round-robin`/`random` 与 `3s` 被动熔断的 L4 负载均衡。

```sh
./xubox security
./xubox run --rm --read-only --cap-drop ALL -u 65534:65534 alpine:latest id
```

## 许可证

MIT License — 详见 [LICENSE](LICENSE)。
