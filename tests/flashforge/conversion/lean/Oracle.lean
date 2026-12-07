import TextureContracts
def main : IO UInt32 := do
  let input ← IO.getStdin
  let output ← IO.getStdout
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    let fields := line.trimAscii.toString.splitOn " "
    let [sizeText, modeText, pText] := fields
      | throw (IO.userError "expected size mode coordinate")
    let some size := sizeText.toInt? | throw (IO.userError "invalid size")
    let some mode := modeText.toNat? | throw (IO.userError "invalid mode")
    let some p := pText.toInt? | throw (IO.userError "invalid coordinate")
    if size ≤ 0 || mode > 2 then throw (IO.userError "outside oracle domain")
    output.putStrLn s!"{size} {mode} {p} {TextureContracts.sampleIndex mode p size}"
  return 0
