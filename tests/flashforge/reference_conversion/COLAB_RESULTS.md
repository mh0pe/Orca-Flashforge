# Reference conversion results, 2026-12-07

The unchanged conversion code gained **19 covered changed-source branch
outcomes**: two ordinary OBJ branches and 17 GLB exception edges. It gained **zero
changed lines** and introduced **zero new branch outcomes into the denominator**.
This is an append to the preserved historical evidence, not a full-coverage claim.
The final combined assessment confirmed no conversion function-count change.
Covered changed-source branch totals moved from **286 to 288** in `CMLoadObj.cpp`
and from **581 to 598** in `CMLoadGlb.cpp`.

The completed Better Colab slot 01 run passed **38 registered cases and 99,525
assertions**, and rejected both designated source mutation controls. The unchanged
common assessor accepted the five raw profiles and all 256 bound artifacts with
zero fixture drift or unresolved fixture bindings. Independent review recomputed
every saved-observation assertion, inspected both control failures, and verified
64 retained original corpus files.

## Actual reference outcomes

| Input group | Observed outcome |
|---|---|
| Four original GLBs | BoxTextured, BoxTexturedNonPowerOfTwo, MultiUVTest and Avocado imported successfully through the textured-conversion loader. Geometry, UVs, transforms, image dimensions and material spans matched the independent data oracle. |
| Five other original GLBs | BoxInterleaved, BoxVertexColors, NegativeScaleTest, TextureSettingsTest and CesiumMilkTruck were rejected when an encountered primitive lacked the required base-color texture. These are compatibility rejection cases. |
| Fifteen original OBJ files | Original file, stream and loader parsing were checked against source text. Fourteen files lacked accepted two-component UVs. Original Spider failed with its literal Windows texture paths on Linux. |
| Ten original MTL files | Names and numerical fields matched the explicitly documented baseline interpretation, including Latin-1 byte transport and the ignored scalar `Ks 0` record in `empty_mat.mtl`. |
| Spider with filename aliases only | Still rejected because the original unterminated final MTL image record was dropped. Every copied file remained byte-identical. |
| Spider with aliases and a generated terminated MTL | Successfully imported **762 vertices and 1,368 triangles**. The generated MTL is the original 731 bytes plus exactly one LF byte. The untouched original remains in the corpus. |
| Valid boundaries and allocation failures | The real Spider geometry exercised the open final material range and a final triangle without a delimiter. Both OBJ reservation failures were observed. All **52** allocations in the real BoxTextured original post-parse path were individually failed, propagated `std::bad_alloc`, and followed by exact successful restoration. |

These results concern the textured-conversion path and its parsers. They do not
claim that every file is unsupported by every other Orca import path, or that the
characterized baseline behaviors conform to all OBJ/glTF requirements.

## Exact coverage gain

| Original source/path | Newly covered outcomes | Evidence |
|---|---:|---|
| `CMLoadObj.cpp`, open final material range | 1 ordinary branch | Line 150, block 30 to 32 |
| `CMLoadObj.cpp`, final triangle without delimiter | 1 ordinary branch | Line 186, block 8 to 11 |
| `CMLoadGlb.cpp`, index construction | 4 exception edges | Lines 143, 147, 148 and 149 |
| `CMLoadGlb.cpp`, material mapping | 2 exception edges | Lines 195 and 197 |
| `CMLoadGlb.cpp`, texture storage | 2 exception edges | Lines 239 and 251 |
| `CMLoadGlb.cpp`, node traversal | 5 exception edges | Lines 48, 54, 57, 62 and 68 |
| `CMLoadGlb.cpp`, coordinate storage | 4 exception edges | Lines 336, 337, 342 and 343 |
| **Total** | **19** | **2 ordinary branches and 17 exception edges** |

GCC 14.2.0 and gcov JSON format 2 matched the historical conversion cohort.
Independent graph comparison also found **38 matching original function graphs,
zero graph mismatches, zero ambiguous closures and zero newly emitted branches**.
This graph check, in addition to matching compiler metadata, supports the branch
union. Parser support sources outside the frozen changed-source scope contribute
no additional numerator to that scope.

The two allocation failures in OBJ and 52 in GLB are test observations, not 54
distinct coverage gains. Only the 19 independently matched, previously uncovered
branch records are credited.

## Diagnostics and limits

The diagnostic archive preserves the original Latin-1 JSON transport failure,
the scalar-MTL oracle correction, the alias-only Spider rejection, and the broad
public-import allocation attempt that exited with SIGABRT after injected
`std::bad_alloc`. That failed attempt receives no positive coverage credit. Its
exact failing frame was not captured, so it does not establish a particular
vendor defect. The final allocation scope is the unchanged original decoded-model
`addNode` and `postProcess` path, checked against successful public import before
and after the sweep.

Original production commit `c45cc8216c184574c36873314ae7caea67c7a1ad`, existing
fixtures, the common assessor and the original reference bytes remain unchanged.
No branch exclusions were added. Known sampler-wrap behavior remains characterized
and unrepaired. The final native run used freshly compiled complete translation
units; its fixture identities were captured before compilation and verified at
completion. The owned Colab session was closed after export; the shared runtime
was left intact.

## Evidence identities

| Artifact | Size or identity |
|---|---|
| `reference-conversion-positive.tgz` | 15,594,281 bytes; SHA256 `44c4821ede94825f3bbdb741c397fe6413af1c09f441b58fb7e9082ea8fee7e8` |
| `reference-conversion-diagnostics.tgz` | 25,079,789 bytes; SHA256 `356cabfd3b2f2a30a35ebaeff615faa9cd1e67fbc08e53a0fdf23ee7a086b855` |
| Native `results.json` | SHA256 `535a1e2813faefb71d3981d7ac1e630ebac727b5bef9f4e234a43ec6978f5237` |
| Executed `reference-driver` | SHA256 `b0e584cbddc99ce5c7637005aa3c64ecc24319532c8ccbcdaef15808446617c1` |
| [Independent admission review](independent-admission-review.json) | SHA256 `41dad82e5d1cbd0db1023181760b25f3638142a9702a7e42e6b085a0ae7c88df` |
| [Graph compatibility review](graph-compatibility-review.json) | SHA256 `78efe11417d4dc2baa01bd14cba2849acf34ce85c77cc3ce7364528ec3b1362a` |

The positive archive contains the native report under `build-v3/results.json`,
the original binary, all raw coverage notes/counters/reports, source and fixture
snapshots, dependency and compiler receipts, original corpus files with notices,
derivation receipts, observations and control evidence. Failed diagnostics are
stored in a separate archive.
