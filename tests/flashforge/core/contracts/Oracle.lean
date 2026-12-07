import Lean.Data.Json
import CoreContracts

open FlashForgeCore

def corpus : List (String × String) :=
  let header := ["HEADER\n"]
  let executable := ["G1 X1\n", "G1 X2\n"]
  let comments := ["; stats\n", "; end\n"]
  let ordered := String.join (reorder header executable comments)
  [("cache_plain_and_newlines/plain.gcode", "AB\nC\n"),
   ("cache_reordering/ordered.gcode", ordered ++ ordered),
   ("cache_marker_boundaries/markers-0", "first\nlast\n"),
   ("cache_marker_boundaries/markers-1", "first\nlast\n"),
   ("cache_marker_boundaries/markers-2", "first\nlast\n"),
   ("cache_marker_boundaries/markers-3", "first\nlast\n"),
   ("cache_marker_boundaries/end-markers", "all\n"),
   ("cache_format_error/format-error.gcode", "after-error\n")]

def bindingRows : Array Lean.Json := Id.run do
  let mut rows := #[]
  for id in ["alpha", ""] do
    for oldPlacement in ["desk", "", "雪"] do
      for placement in ["rack", "", "雪"] do
        for name in ["Renamed", "", "雪\n\"printer\""] do
          for pid in [0, 1, 42, 65535] do
            for modify in [false, true] do
              let old : Binding := { id, name := "Before", placement := oldPlacement, pid := 17 }
              let updated := updateBinding old name placement pid modify
              let actual := Lean.Json.mkObj [
                ("dev_id", .str updated.id), ("dev_name", .str updated.name),
                ("dev_placement", .str updated.placement), ("dev_pid", .str (toString updated.pid))]
              rows := rows.push (Lean.Json.mkObj [
                ("id", .str id), ("old_placement", .str oldPlacement), ("name", .str name),
                ("placement", .str placement), ("pid", Lean.toJson pid), ("modify", .bool modify),
                ("result", actual)])
  return rows

def main : IO Unit := do
  let rows := corpus.toArray.map fun (path, contents) =>
    Lean.Json.mkObj [("path", .str path), ("contents", .str contents), ("comparison", .str "bytes")]
  let rows := rows.push (Lean.Json.mkObj [
    ("path", .str "binding_oracle_corpus/bindings.json"),
    ("contents", .str (Lean.Json.arr bindingRows).compress), ("comparison", .str "json")])
  (← IO.getStdout).putStrLn (Lean.Json.arr rows).compress
