# Synthetic protocol fixtures

Every JSON file in this directory is hand-authored synthetic test data. None is
a device capture, account record, production response, or assertion of live
printer compatibility. Hostnames use the reserved `.invalid` domain.

Field names, type distinctions, and transport-specific mappings come from the
retained evidence indexed in `docs/PROTOCOL_EVIDENCE.md`. Values deliberately
separate tool color from slot color, minutes from reported seconds, and ratios
from integer percentages so accidental conversions are observable.

The three detail fixtures represent the same selected scalar telemetry through
different dialects. LAN lacks identity/job fields in this recovered subset.
The connection fixture reports zero cumulative seconds despite a nonzero
minute count to verify that availability is independent of numerical value.
The fixture does not assert that a real printer would emit those totals together.

Expected request JSON is an independent contract fixture. Its object key order
is insignificant; tests compare parsed JSON structures.
