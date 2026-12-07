import Lean.Data.Json
import DeviceFilterContracts

open DeviceFilterContracts

def nativeComparisonRows (rowHeight narrow wide : Nat) : Array Lean.Json := Id.run do
  let mut rows := #[]
  for old in [false, true] do
    for next in [false, true] do
      for hit in [false, true] do
        rows := rows.push (Lean.Json.mkObj [
          ("kind", .str "press"), ("old", .bool old), ("next", .bool next),
          ("hit", .bool hit), ("pressed", .bool next), ("emitted", Lean.toJson (emitted old next hit))])
  for pressed in [false, true] do
    for hover in [false, true] do
      for selected in [false, true] do
        let (background, foreground) := colors pressed hover selected
        rows := rows.push (Lean.Json.mkObj [
          ("kind", .str "color"), ("pressed", .bool pressed), ("hover", .bool hover),
          ("selected", .bool selected), ("background", Lean.toJson background), ("foreground", Lean.toJson foreground)])
  for (stage, widths) in [("empty", []), ("two_rows", [wide, narrow]),
      ("cleared", []), ("readded_one", [narrow]), ("readded_two", [narrow, wide])] do
    let (width, height) := layout widths rowHeight
    rows := rows.push (Lean.Json.mkObj [
      ("kind", .str "layout"), ("stage", .str stage), ("widths", Lean.toJson widths),
      ("row_height", Lean.toJson rowHeight), ("width", Lean.toJson width), ("height", Lean.toJson height)])
  return rows

def main (arguments : List String) : IO Unit := do
  let [heightText, narrowText, wideText] := arguments
    | throw (IO.userError "Expected the three bound native layout inputs")
  let some height := heightText.toNat? | throw (IO.userError "Invalid row height")
  let some narrow := narrowText.toNat? | throw (IO.userError "Invalid narrow width")
  let some wide := wideText.toNat? | throw (IO.userError "Invalid wide width")
  if height == 0 || height > 256 || narrow == 0 || narrow >= wide || wide > 4096 then
    throw (IO.userError "Native inputs exceed the bounded correspondence domain")
  (← IO.getStdout).putStrLn (Lean.Json.arr (nativeComparisonRows height narrow wide)).compress
