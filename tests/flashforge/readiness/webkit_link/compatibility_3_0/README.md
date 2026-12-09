# Historical WebKit2 module 3.0 compatibility

The final module allowance now accepts `webkit2gtk-3.0` as well as 4.0 and
4.1. Only that allowance and its two help strings changed. The selected-SDK
discovery, conflicting-ABI checks, and pkg-config imported target are unchanged.

## Primary-source evidence

The [official WebKitGTK 2.4.11 source release](https://webkitgtk.org/releases/webkitgtk-2.4.11.tar.xz)
is 9,869,100 bytes with SHA-256
`588aea051bfbacced27fdfe0335a957dca839ebe36aa548df39c7bbafdb65bf7`.
Its sources establish the following:

| Source file | Evidence |
| --- | --- |
| `Source/autotools/FindDependencies.m4` | GTK3 selects WebKit API 3.0; WebKit2 explicitly rejects GTK2. |
| `configure.ac` | Generates `webkit2gtk-3.0.pc` for that API. |
| `Source/WebKit2/webkit2gtk.pc.in` | Requires GTK3 and the matching `javascriptcoregtk-3.0` package. |
| `WebKitWebView.h` and `WebKitJavascriptResult.h` | Declare all three functions directly used by production `WebView.cpp`. |

The three declarations match production token-for-token after whitespace
normalization, including their return and parameter types. Exact file hashes,
source excerpts, and declaration comparisons are retained in
`primary-source-compatibility.json`.

This establishes a concrete reason to accept an SDK that already selects
WebKit2/GTK3 module 3.0. It does not establish that every stock wxWidgets 3.0
SDK uses that module. The primary
[wxWidgets 3.0.0 configure source](https://raw.githubusercontent.com/wxWidgets/wxWidgets/v3.0.0/configure.in)
contains no WebKit2 discovery; the
[wxWidgets 3.0.5.1 configure source](https://raw.githubusercontent.com/wxWidgets/wxWidgets/v3.0.5.1/configure.in)
explicitly selects module 4.0 before falling back to WebKit1. Their identities
and this distinction are included in the receipt.

## Actual current-SDK regression check

The corrected helper SHA-256 is
`28126af27946a97e307cabd384242ef0c8f79f592372d29339e9ff6701ae21c4`.
The unchanged three-symbol fixture was configured in a new isolated directory
against this exact helper and the real wxWidgets 3.2.4 / WebKit 4.1 SDK.

Configuration, compilation, executable linking through the static probe
library, and the pointer-only run all returned 0. The final link rule contains
both WebKit 4.1 and JavaScriptCore 4.1. `compatibility-positive.tar.gz`
preserves the exact helper, all three command logs, receipt, link rule,
configure cache, generated build graph, and successful small executable.
`positive-results.json` records their verified hashes and source identities.

The original WebKit 4.1 proof remains frozen at helper hash
`84c06b5cd5a6925fcc5565bee1295232374ecdcc6a60884a6fa9d12be769d2b9`.
This follow-up does not replace or relabel that execution.

**No SDK exposing `webkit2gtk-3.0` was built or executed.** Its compatibility
evidence is the historical package definition and the matching production API
declarations. Neither the source review nor the current-SDK symbol probe
establishes whole-application compatibility with every historical wx release,
browser behavior, a successful full application link, or runtime source coverage.
