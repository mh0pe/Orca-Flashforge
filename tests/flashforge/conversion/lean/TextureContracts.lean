import Std
/- Independent integer image-wrapping specification. Finite comparison with the
original C++ does not certify universal C++ equivalence, overflow or pointers. -/
namespace TextureContracts
def clampIndex (p size : Int) : Int :=
  if p < 0 then 0 else if size ≤ p then size - 1 else p
def repeatIndex (p size : Int) : Int := p % size
def mirrorIndex (p size : Int) : Int :=
  let q := p % (2 * size)
  if q < size then q else 2 * size - 1 - q
def sampleIndex (mode : Nat) (p size : Int) : Int :=
  if mode = 0 then clampIndex p size
  else if mode = 1 then repeatIndex p size else mirrorIndex p size
theorem clamp_bounded (p size : Int) (positive : 0 < size) :
    0 ≤ clampIndex p size ∧ clampIndex p size < size := by
  unfold clampIndex
  split <;> (try split) <;> omega
theorem repeat_bounded (p size : Int) (positive : 0 < size) :
    0 ≤ repeatIndex p size ∧ repeatIndex p size < size := by
  have nonnegative := Int.emod_nonneg p (by omega : size ≠ 0)
  have bounded := Int.emod_lt_of_pos p positive
  simpa [repeatIndex] using And.intro nonnegative bounded
theorem mirror_bounded (p size : Int) (positive : 0 < size) :
    0 ≤ mirrorIndex p size ∧ mirrorIndex p size < size := by
  have nonnegative := Int.emod_nonneg p (by omega : 2 * size ≠ 0)
  have bounded := Int.emod_lt_of_pos p (by omega : 0 < 2 * size)
  dsimp [mirrorIndex]
  split <;> omega
theorem clamp_fixed (p size : Int) (inside : 0 ≤ p ∧ p < size) :
    clampIndex p size = p := by
  simp [clampIndex, show ¬p < 0 by omega, show ¬size ≤ p by omega]
theorem repeat_fixed (p size : Int) (inside : 0 ≤ p ∧ p < size) :
    repeatIndex p size = p := by
  exact Int.emod_eq_of_lt inside.1 inside.2
theorem mirror_fixed (p size : Int) (inside : 0 ≤ p ∧ p < size) :
    mirrorIndex p size = p := by
  have h := Int.emod_eq_of_lt inside.1 (show p < 2 * size by omega)
  simp [mirrorIndex, h, inside.2]
theorem repeat_periodic (p size : Int) :
    repeatIndex (p + size) size = repeatIndex p size := by
  simp [repeatIndex]
theorem mirror_periodic (p size : Int) :
    mirrorIndex (p + 2 * size) size = mirrorIndex p size := by
  simp [mirrorIndex]
theorem sample_bounded (mode : Nat) (p size : Int) (positive : 0 < size) :
    0 ≤ sampleIndex mode p size ∧ sampleIndex mode p size < size := by
  unfold sampleIndex
  split
  · exact clamp_bounded p size positive
  · split
    · exact repeat_bounded p size positive
    · exact mirror_bounded p size positive
#print axioms clamp_bounded
#print axioms repeat_bounded
#print axioms mirror_bounded
#print axioms clamp_fixed
#print axioms repeat_fixed
#print axioms mirror_fixed
#print axioms repeat_periodic
#print axioms mirror_periodic
#print axioms sample_bounded
end TextureContracts
