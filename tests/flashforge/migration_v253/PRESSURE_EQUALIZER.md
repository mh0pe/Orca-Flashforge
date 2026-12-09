# Retained pressure equalizer assertion

The historical fork commented out the extrusion precondition in
`advance_segment_beyond_small_gap`. The maintained target at
`40c05129f566f3aef354ef4f9a6b3761fc678365` keeps that assertion. No equivalent
valid-input failure has been established, so this rebase keeps the invariant.

The only caller in the target is the segmentation loop in `process_layer`.
Its first search either finds an extruding line or reaches the vector end. In
the latter case the inner loop does not call the helper. In the former case,
the next search finds the first nonextruding line after at least one extrusion,
or the vector end. The preceding element is therefore an extrusion. A helper
continuation is returned only when another extruding line is found. These
conditions are preserved across every inner-loop iteration. The helper's
assertion is consistent with this maintained call path.

The migration tests use the public `LayerResult` API. They cover empty and
travel-only layers, retraction/deretraction, adjacent extrusions, comments,
zero/short/threshold/long travel gaps, trailing travel and buffered layer
identity. Inputs without the adjustable-extrusion tags must retain every
toolpath byte. The tests exercise the segmentation behavior without removing
the precondition or calling private methods with impossible state.

This is a target-side contract review and a native regression source. The
full Release builds must compile and execute the tests. Release execution
does not itself establish execution of a debug assertion, and none of this
grants original changed-line/branch coverage or changes the frozen assessor.
