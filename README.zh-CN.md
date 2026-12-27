# XuBox

[English](README.md) | 简体中文 | [官网](https://xubox.xulang.org/zh/)

**使用纯 Xu 语言编写的零 GC、单二进制、跨平台容器引擎与原生桌面端。**

XuBox 是一个兼容 Docker/OCI 标准的容器引擎，基于 [Xu](https://xulang.org) 语言（`v0.21.1+`）构建，面向 **macOS**、**Linux** 与 **Windows**，并提供零 WebView 的原生桌面应用（`XuBox.app`、`XuBox.exe` 及 Linux 桌面端）。

> 学术论文、协议与技术标准致谢：请参阅 [REFERENCES.md](REFERENCES.md)。

## 核心特性

- **单二进制纯 Xu 架构（零 GC、零 QEMU、零第三方子进程）**：Xu 启动阶段严格单线程（`G_MT_ACTIVE == 0`），使 `xubox __shim` 能够在纯 Xu 中直接调用 Linux namespace / `pivot_root` / `ioctl` 系统调用；macOS 与 Windows 运行内置的纯 Xu 硬件加速 micro-VMM（`xubox __vmm`），不依赖外部二进制（无 QEMU、无 `wsl.exe`、无 `nsenter`、无 `ip`）。
- **编译期资源安全（`@obligation`）**：文件锁（`StoreLock`）与挂载租约（`MountObligation`）必须在每条控制流路径上显式释放、提交或回滚（`XU024`）。
- **路线 A 跨平台执行架构**：
  - **Linux**：原生内核隔离（`__shim` -> fork PID 1、namespace、OverlayFS 与 CoW 回退、`pivot_root`、cgroups v2、纯 Xu `ioctl` 网桥/回环配置、内置容器 DNS、M:N TCP 端口转发）。
  - **macOS**：内置纯 Xu ARM64 micro-VMM（`Hypervisor.framework` `hv_vcpu_run` + 硬件 `GICv3`、纯 Xu FDT v17 构建器、16550A UART、VirtIO-MMIO v2 Blk/9P2000.L/Net/RNG、用户态 ARP/ICMP/UDP-DNS/TCP-NAT、HTTP `101` TCP 端口隧道以及纯 Xu `070701` `cpio.gz` initramfs 叠加层）。
  - **Windows**：内置纯 Xu `WinHvPlatform.dll`（WHPX）VMM 后端架构，直接加载 64 位 `bzImage` 并复用同一套纯 Xu VirtIO-MMIO / 9P / NAT 协议栈。
- **三层 XUN 配置与宿主机持久化**：
  - 全局引擎与容器默认策略位于 `config.xun`（`registry_mirrors`、`alpine_mirrors`、VM 配置与 `containers:` 默认项）。
  - 支持声明式单容器配置（`container.xun`，通过 `xubox run -c`）、镜像构建（`Boxfile.xun`）与多容器编排（`compose.xun` / `docker-compose.yml`）。
  - 每个容器的 `containers/<id>/config.xun` 与 `state.xun` 直接持久化在宿主机文件系统中（跨 micro-VM 重启保留），可通过 `xubox inspect` 或桌面端检查器查看。
- **OCI Registry v1.1 + 多阶段构建 + Compose**：
  - 直连 Docker Hub、GHCR 与私有仓库拉取/推送（Bearer 鉴权、跨主机重定向脱敏、多架构 Manifest Index、`xu.scope` 并发 Blob 下载、SHA-256 校验、PAX tar + GZIP/ZSTD + `.wh.*` whiteout 处理）。
- **混合后量子镜像签名（`Ed25519 + ML-DSA-65`）**：使用 RFC 8032 Ed25519 与 NIST FIPS 204 ML-DSA-65 同时对 OCI Manifest 进行签名与验签（`xubox sign` / `xubox verify`）。
- **纯 Xu 类 Kubernetes 集群编排**：声明式 `.xun` 集群清单（`configs`、`secrets`、`deployments`、`services`、`probe`），期望状态协调循环支持镜像或 Config/Secret 变更滚动更新、就绪探针（`http`/`tcp`/`exec`）、Pod-IP 别名网络、内置 M:N L4 轮询 TCP Service 负载均衡及多节点调度（`xubox cluster init|join|nodes|status|reconcile|leave`）。
- **Docker 兼容 REST API（`xubox serve`）**：提供 `/_ping`、`/version`、`/info`、`/images/*`、`/containers/*`、`/networks`、`/volumes`，以及 `/xubox/v1/*` 结构化 RPC（含配置/容器同步、inspect 与集群控制面/节点路由）和 `/xubox/v1/tunnel` 原始 TCP 升级隧道。
- **原生零 WebView 桌面工作台 GUI**：基于 Xu `#ui` + `#ui/draw` + `#ui/widgets`（`--desktop --no-webview`）构建的 Ocean-Slate 左侧边栏工作台，支持实时搜索过滤、矢量图标、可折叠快捷创建、`.xun` 配置启动、多行日志/配置/Exec 控制台、容器默认策略设置，以及实时热切换多语言界面（`auto`、`zh-CN`、`zh-TW`、`en-US`、`ja-JP`）。

## 项目结构

```text
main.xu                 # 单二进制入口分发（__shim、__vmm、__proxy、UI、selftest、CLI）
config.xun              # 默认 XUN 配置模板（镜像源、VM、代理、容器默认策略）
examples/               # 声明式配置模板（container.xun、compose.xun、Boxfile.xun、cluster.xun）
internal/
  core/                 # 核心类型、@obligation StoreLock、XUN 配置/索引/规范解析、JSON 与系统辅助
  oci/                  # 内容寻址 Blob、tar/whiteout 层、save/load、后量子签名、Registry v2
  vmm/                  # 纯 Xu micro-VMM：FDT v17/zboot/bzImage、UART、VirtIO-MMIO、9P、NAT、HVF/WHPX/KVM
  runtime/              # Linux FFI 与 @obligation MountObligation、cgroups v2、ioctl 网络、容器、构建、Compose
  cluster/              # 纯 Xu 类 K8s 编排器：清单、调度器、L4 轮询 LB、期望状态协调器
  daemon/               # 纯 Xu initramfs 叠加层、VM 生命周期、宿主机<->VM 配置同步、端口代理、REST API
  cli/                  # CLI 子命令（run -c、ps、inspect、apply/get/scale/describe/delete/cluster、config）
  desktop/              # 原生零 WebView Ocean-Slate 桌面工作台（辅助、模型、布局、事件、i18n、应用）
  selftest/             # 离线自测、无头 UI PNG 导出与真实 micro-VM 端到端验证套件
```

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

# 从声明式 XUN 配置文件运行容器
./xubox run -d --config examples/container.xun
./xubox ps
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
  - https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.20/releases/
  - https://mirrors.aliyun.com/alpine/v3.20/releases/
  - https://dl-cdn.alpinelinux.org/alpine/v3.20/releases/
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

## 许可证

MIT License — 详见 [LICENSE](LICENSE)。
