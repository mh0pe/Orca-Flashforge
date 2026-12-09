# Full application link failure and OSMesa configure control

The native Linux build in CI run **48189261903**, source commit
`dd37056e22c07c765f5eb0b1c90d796ebde43a0d`, completed source compilation and
reached build step **598/598**, linking `src/Flash Studio`. The executable link
failed because the linker could not find `-lOSMesa`. This receipt records no
successful executable link or application launch.

## Actual executions

| Execution | Result | What it establishes |
| --- | --- | --- |
| CI native application build | Final executable link failed with `cannot find -lOSMesa` | Source compilation reached the final link; the requested library was unavailable. |
| Existing Colab build tree, repaired CMake, package absent | Configure returned 1 with the new actionable OSMesa diagnostic | The repair detects this dependency failure during configuration. |
| `apt-get install -y --no-install-recommends libosmesa6-dev` | Returned 0 | Added exactly `libosmesa6` and `libosmesa6-dev`, each `25.1.7-1ubuntu2~24.04.2`; no changed or removed package records. |
| Same Colab configure command after installation | Returned 0; configuration and generation completed | The installed library resolves as `/usr/lib/x86_64-linux-gnu/libOSMesa.so`. |

The CI and Colab rows are separate executions. The configure checks bind to
`src/slic3r/CMakeLists.txt` SHA-256
`2ca81930f1a1fcc06ad4669bbefb542285efee527e18886990afc17fbda89cfd`,
which is also the file at repair commit
`3a91f470f3b895024f5b7e7d2c24344ab034e3ba`. This file identity does not assert
that every file in the shared Colab tree matched that commit.

## Preserved evidence

- `ci-artifact.zip` is the unchanged official 15-member CI artifact, including
  the complete build/configure logs, compiler and wx versions, source identity,
  CMake cache, compile commands, and package inventory. Its independently
  verified SHA-256 is
  `65dfb3a87c7568dfb6b748a78cc41324fc2fa49b9231e0d96edf9db4469907ee`.
- `configure-control.tar.gz` preserves the execution receipt, all three raw
  logs, both complete package snapshots, and the exact before/after public
  CMake source files. Compression changes no member bytes.
- `results.json` gives every member's size and SHA-256, the measured package
  delta, tool identities, source binding, commands and recorded return codes.

Integrity verification checked the original CI artifact hash and CRCs, all
15 extracted files against their archive bytes, every control log against
the execution receipt, the production CMake against its hash and Git commit,
both package inventories, and an exact compressed-member round trip. The
resolved library binary itself is not included; its identity is retained
from the execution receipt.

These are compile, link-failure, dependency-installation, and configure
observations. They add no original-source runtime coverage and do not establish
application startup, printer communication, or physical printing.
