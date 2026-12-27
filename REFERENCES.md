# References & Standards Acknowledgments

> **Maintenance Rule**: Audit and update this file before every release (and whenever new algorithms, papers, protocols, or technical standards are added).

`XuBox` (`github.com/xulang-org/xubox`) builds on open container, networking, archive, virtualization, and cryptographic specifications. All implementations are written in pure Xu using the Xu standard library.

## Container & Image Specifications

- **OCI Image Format Specification v1.1.0**: Open Container Initiative (2024), [*OCI Image Format Specification*](https://github.com/opencontainers/image-spec/blob/v1.1.0/spec.md) — content-addressable blobs, manifest index, layer diff IDs, whiteout markers (`.wh.*`, `.wh..wh..opq`), and image config JSON (`internal/core/types.xu`, `internal/oci/blob_store.xu`, `internal/oci/layer_tar.xu`, `internal/oci/image_archive.xu`, `internal/oci/registry.xu`).
- **OCI Distribution Specification v1.1.0**: Open Container Initiative (2024), [*OCI Distribution Specification*](https://github.com/opencontainers/distribution-spec/blob/v1.1.0/spec.md) — `/v2/` pull/push endpoints, Bearer token auth challenge, chunked/monolithic uploads, and digest verification (`internal/oci/registry.xu`, `internal/daemon/server.xu`).
- **OCI Runtime Specification v1.2.0**: Open Container Initiative (2024), [*OCI Runtime Specification*](https://github.com/opencontainers/runtime-spec/blob/v1.2.0/spec.md) — Linux namespaces, `pivot_root`, mount propagation, cgroups v2 resource controls, and container lifecycle state transitions (`internal/runtime/linux_ffi.xu`, `internal/runtime/cgroup.xu`, `internal/runtime/container.xu`, `internal/core/types.xu`).
- **Docker Engine API (v1.45 compatibility subset)**: Docker Inc., [*Docker Engine API Reference*](https://docs.docker.com/reference/api/engine/) — compatible JSON routes served by `xubox serve` (`internal/daemon/server.xu`).
- **Borg, Omega, and Kubernetes**: B. Burns, B. Grant, D. Oppenheimer, E. Brewer, & J. Wilkes (*Communications of the ACM* 59(5), 2016), [*Borg, Omega, and Kubernetes*](https://doi.org/10.1145/2890784) — declarative desired-state reconciliation loop, Replica/Deployment controller, label-selector Service L4 round-robin load balancing, Config/Secret injection, health probes, and anti-affinity multi-node scheduling (`internal/cluster/types.xu`, `internal/cluster/manifest.xu`, `internal/cluster/scheduler.xu`, `internal/cluster/lb.xu`, `internal/cluster/controller.xu`).

## Archive, Compression & Initramfs Formats

- **POSIX.1-2001 PAX / USTAR tar**: IEEE Std 1003.1-2001 (PAX extended headers, GNU longname/longlink) — layer extraction/packing and `save`/`load` archives via Xu `#archive/tar` (`internal/oci/layer_tar.xu`, `internal/oci/image_archive.xu`).
- **GZIP (RFC 1952)**: P. Deutsch (IETF RFC 1952, 1996), [*GZIP file format specification version 4.3*](https://www.rfc-editor.org/rfc/rfc1952) — layer and initramfs compression via Xu `#compress/gzip` (`internal/oci/blob_store.xu`, `internal/daemon/initrd_cpio.xu`).
- **Zstandard (RFC 8878)**: Y. Collet & M. Kucherawy (IETF RFC 8878, 2021), [*Zstandard Compression and the 'application/zstd' Media Type*](https://www.rfc-editor.org/rfc/rfc8878) — optional ZSTD OCI layer decoding via Xu `#compress/zstd` (`internal/oci/blob_store.xu`).
- **Linux `newc` (`070701`) Initramfs Archive**: Linux Kernel Documentation, [*Driver/Ramfs/Initramfs Buffer Format*](https://docs.kernel.org/driver-api/early-userspace/buffer-format.html) — pure-Xu `070701` `cpio.gz` initrd overlay builder (`internal/daemon/initrd_cpio.xu`).

## Networking & Configuration Formats

- **Linux Netlink (RFC 3549) & BSD Socket `ioctl`**: J. Salim, H. Khosravi, A. Kleen, A. Kuznetsov (IETF RFC 3549, 2003), [*Linux Netlink as an IP Services Protocol*](https://www.rfc-editor.org/rfc/rfc3549) — container bridge/loopback setup via pure-Xu `socket` + `ioctl` (`internal/runtime/net_linux.xu`).
- **Domain Name System (RFC 1035)**: P. Mockapetris (IETF RFC 1035, 1987), [*Domain Names - Implementation and Specification*](https://www.rfc-editor.org/rfc/rfc1035) — embedded container service-discovery DNS responder (`internal/runtime/net_linux.xu`).
- **X Unquoted Notation (XUN)**: Xu Authors, [*XUN Specification*](https://github.com/xulang-org/xun) — `config.xun`, `index.xun`, `Boxfile.xun`, and `compose.xun` (`internal/core/config.xu`, `internal/core/index_store.xu`, `internal/core/spec_parser.xu`, `internal/runtime/builder.xu`, `internal/runtime/compose.xu`).

## Cryptography & Post-Quantum Image Signing

- **SHA-256 (NIST FIPS 180-4)**: NIST (2015), [*Secure Hash Standard (SHS)*](https://doi.org/10.6028/NIST.FIPS.180-4) — content-addressable blob digests via Xu `#crypto/sha256` (`internal/oci/blob_store.xu`, `internal/oci/registry.xu`).
- **BLAKE3**: Jack O'Connor, Jean-Philippe Aumasson, Samuel Neves, Zooko Wilcox-O'Hearn (2020), [*BLAKE3: one function, fast everywhere*](https://github.com/BLAKE3-team/BLAKE3-specs) — build layer cache keys via Xu `#crypto/blake3` (`internal/runtime/builder.xu`).
- **Ed25519 (RFC 8032)**: S. Josefsson & I. Liusvaara (IETF RFC 8032, 2017), [*Edwards-Curve Digital Signature Algorithm (EdDSA)*](https://www.rfc-editor.org/rfc/rfc8032) — hybrid image signing via Xu `#crypto/ed25519` (`internal/oci/pq_sign.xu`).
- **ML-DSA-65 (NIST FIPS 204)**: NIST (2024), [*Module-Lattice-Based Digital Signature Standard*](https://doi.org/10.6028/NIST.FIPS.204) — post-quantum hybrid image signing and verification via Xu `#crypto/mldsa` (`internal/oci/pq_sign.xu`).

## Virtualization, Device Tree & Built-In VMM Protocols

- **Devicetree Specification v0.4**: devicetree.org (2023), [*Devicetree Specification v0.4*](https://devicetree-specification.readthedocs.io/en/v0.4/) — pure-Xu FDT v17 builder for ARM64 `linux,dummy-virt` boot (`internal/vmm/fdt_boot.xu`).
- **OASIS Virtual I/O Device (VirtIO) v1.2**: OASIS (2022), [*Virtual I/O Device (VIRTIO) Version 1.2*](https://docs.oasis-open.org/virtio/virtio/v1.2/virtio-v1.2.html) — modern VirtIO-MMIO v2 transport, split virtqueues, VirtIO-Blk, VirtIO-Net, VirtIO-9P, and VirtIO-RNG (`internal/vmm/virtio_mmio.xu`, `internal/vmm/virtio_9p.xu`, `internal/vmm/net_nat.xu`).
- **ARM PSCI 1.0 (DEN0022D.b)**: Arm Ltd. (2021), [*Power State Coordination Interface*](https://developer.arm.com/documentation/den0022/db/) — HVC64/SMC64 power management handlers (`internal/vmm/backend.xu`).
- **ARM GICv3 Architecture Specification (IHI 0069H)**: Arm Ltd. (2022), [*ARM Generic Interrupt Controller Architecture Specification*](https://developer.arm.com/documentation/ihi0069/h/) — Apple `hv_gic_create` SPI/PPI interrupt routing (`internal/vmm/backend.xu`, `internal/vmm/fdt_boot.xu`).
- **9P2000.L (VirtFS)**: E. Van Hensbergen & R. Minnich (2005), [*Grave Robbers from Outer Space: Using 9P2000 Under Linux*](https://www.usenix.org/legacy/events/usenix05/tech/freenix/hensbergen.html) — pure-Xu VirtIO-9P host directory sharing (`internal/vmm/virtio_9p.xu`).
- **IPv4 / ICMP / TCP / ARP**: IETF [RFC 791](https://www.rfc-editor.org/rfc/rfc791) (1981), [RFC 792](https://www.rfc-editor.org/rfc/rfc792) (1981), [RFC 793](https://www.rfc-editor.org/rfc/rfc793) (1981), and [RFC 826](https://www.rfc-editor.org/rfc/rfc826) (1982) — pure-Xu user-mode L2/NAT/hostfwd networking (`internal/vmm/net_nat.xu`).
