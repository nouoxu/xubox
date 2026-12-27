# Contributing to `xubox`

Thank you for your interest in contributing to `xubox`!

This repository is open to community Pull Requests and follows the [XU GitHub Repository Rules](https://github.com/xulang-org/xulang-org/blob/main/.github/REPOSITORY_RULES.md) and [XU Coding Standards](https://github.com/xulang-org/xu/blob/main/.github/XU_CODING_STANDARDS.md).

## Workflow

1. Fork this repository and create a task branch from `dev`.
2. Make focused changes and open a Pull Request targeting `dev` (`main` is reserved for verified releases and hotfixes).
3. Update `version:` in `xu.xun` when changing source code, assets, dependencies, or module documentation.
4. Keep your genuine Git author identity; do not add unconfirmed `Co-authored-by:` trailers.
5. Update [REFERENCES.md](REFERENCES.md) whenever adding or modifying algorithms, papers, RFCs, or technical standards.

## Verification

Ensure you have the Xu compiler toolchain matching `xu.xun` installed on your `PATH` (or a sibling `../xu/bin/xu` checkout), then run from the repository root:

```sh
make check
make build
make test
```

When changing desktop UI or cross-platform code, also verify the applicable build targets (`make app`, `make win`, `make linux`) and include the test output in your Pull Request.

Do not commit build binaries (`xubox`, `XuBox.app/`, `dist/`, `build/`), logs, debug screenshots, or local configuration files. Stage explicit file paths and run `python3 scripts/check_git_hygiene.py --staged` and `python3 scripts/module_versions.py --check` before committing.
