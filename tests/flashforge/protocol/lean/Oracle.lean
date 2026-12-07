import FlashForgeContracts

def main : IO UInt32 := do
  let input ← IO.getStdin
  let output ← IO.getStdout
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    let some value := line.trimAscii.toString.toInt?
      | throw (IO.userError "expected an integer")
    if value < -2147483648 || value > 2147483647 then
      throw (IO.userError "input outside signed 32-bit domain")
    output.putStrLn s!"{value} {FlashForgeContracts.errorCode value}"
  return 0
