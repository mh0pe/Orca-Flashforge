import Std

/- Independent model of the frozen FlashForge error mapping. Kernel proofs
concern this definition. Finite native comparison is not universal C++ refinement.
Reconstructed after workspace loss; all evidence must be generated afresh. -/
namespace FlashForgeContracts

def errorCode (code : Int) : Nat :=
  if code = 0 then 0
  else if 1 ≤ code ∧ code ≤ 3 then code.toNat + 2
  else if code = 1001 then 6
  else if 2001 ≤ code ∧ code ≤ 2008 then (code - 1994).toNat
  else if code = 3001 then 15
  else 1

theorem errorCode_bounded (code : Int) : errorCode code ≤ 15 := by
  unfold errorCode
  repeat' (first | split | omega)

theorem success_iff (code : Int) : errorCode code = 0 ↔ code = 0 := by
  unfold errorCode
  repeat' (first | split | omega)

theorem never_unsupported (code : Int) : errorCode code ≠ 2 := by
  unfold errorCode
  repeat' (first | split | omega)

theorem negative_is_error (code : Int) (negative : code < 0) : errorCode code = 1 := by
  unfold errorCode
  repeat' (first | split | omega)

theorem above_range_is_error (code : Int) (above : 3001 < code) : errorCode code = 1 := by
  unfold errorCode
  repeat' (first | split | omega)

#print axioms errorCode_bounded
#print axioms success_iff
#print axioms never_unsupported
#print axioms negative_is_error
#print axioms above_range_is_error

end FlashForgeContracts
