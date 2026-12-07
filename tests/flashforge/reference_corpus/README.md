# Public reference corpus for original-code coverage

This manifest selects 36 reference inputs from six public repositories, with
86 hash-bound source, companion and attribution files. It is pinned to corpus
version `2026-12-07-v1`. The frozen production baseline remains
`c45cc8216c184574c36873314ae7caea67c7a1ad`.

Fetch the byte-identical upstream inputs and inspect their structure:

```sh
python3 tests/flashforge/reference_corpus/fetch.py
python3 tests/flashforge/reference_corpus/verify.py
```

The downloaded `sources/` tree is ignored by Git. Every source URL includes its
immutable commit. The fetcher verifies both SHA-256 and upstream Git blob SHA-1;
the inspector binds selected inputs and existing companions to that inventory.
Neither helper executes downloaded source code or communicates with a printer.

## Selected inputs

| Kind | Count | Intended characterization |
| --- | ---: | --- |
| Khronos GLB | 9 | Textures, vertex colors, multiple UVs, transforms, interleaving and sampler modes |
| Assimp OBJ | 15 | Geometry/material syntax and parser, dependency, color and whitespace cases |
| Official positive 3MF | 5 | Core, material and production-extension examples |
| Complete multicolor projects | 2 | Saved settings, painted faces and multiple plates |
| Official negative 3MF | 2 | Missing model targets in package relationships |
| FlashForge discovery packets | 3 | External legacy/modern protocol examples |

See [the catalog](CATALOG.md) for all entry points, intended purposes and source
links. The manifest retains all per-model license records and source-specific
notices. No collection-wide license replaces the original terms.

The two complete projects, `kuwait.3mf` and `turkey.3mf`, carry upstream Bambu-family
settings. They are inputs for import characterization, not known-good FlashForge
print jobs. Their original ZIP/XML bytes remain unchanged.

## Explicit source conditions

The two official negative 3MF files point to absent `/wrong/3dmodel.model` and
`/3D./3dmodel.model` targets. Assimp's `cube_mtllib_after_g.obj` refers to a `.mat`
name while the retained companion is `.mtl`; `mtl_different_folder.obj` references
an absent `folder/image.jpg`; some inputs use undeclared materials. The manifest
labels these conditions instead of repairing the original reference bytes.
The non-UTF-8 `box_spaces.mtl` is inspected through an explicitly recorded
lossless Latin-1 byte view without claiming an original text encoding.

The discovery packets are externally authored test fixtures whose original
hardware-capture provenance is not independently established. Original
`MultiComUtils.cpp` receives already-decoded `fnet_lan_dev_info` structures from
the external `fnet_getLanDevList` SDK call. No raw UDP decoder is present in the
frozen repository. Consequently these three packets cannot independently earn
original parser coverage.

## Execution and coverage

Structural inspection is acquisition evidence. Native execution lives in the
separate `reference_conversion` and `reference_3mf` suites. Those suites must
retain original production hashes, independent expectations, executed binary
identities, isolated positive counters and raw compiler coverage before their
reports can enter the unchanged aggregate assessor. Source-negative designation
does not substitute for an observed frozen-application outcome.

Inputs that lack textures can be valid general-purpose models while being
rejected by the original specialized color-conversion loader. Such outcomes
must be asserted and reported according to the actual original entry point.

Reference acquisition does not resolve unreachable production paths, missing
platform execution or the complete-source denominator. The baseline gate is
unchanged.

## Accepted native execution

The two reference suites are now admitted: **66 named cases and 99,853
assertions** exercised all 33 model/project references and 10 companion MTLs.
See [the exact comparison](coverage-comparison.json),
[the continuation record](continuation.json), and the component results for
[conversion](../reference_conversion/COLAB_RESULTS.md) and
[3MF](../reference_3mf/COLAB_RESULTS.md). The gain is 19 existing raw branch
outcomes and two importer-function executions, with unchanged denominators.
Expected rejections are part of these characterization tests.
