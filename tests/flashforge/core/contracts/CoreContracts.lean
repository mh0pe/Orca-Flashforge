import Std

/-!
Independent contracts for frozen core behavior. These theorems concern Lean
definitions. Finite native comparisons do not prove universal C++ refinement.
Reconstructed source after workspace loss; proofs must be rerun.
-/
namespace FlashForgeCore

def reorder {α : Type} (header executable comments : List α) : List α :=
  header ++ comments ++ executable

theorem reorder_length {α : Type} (header executable comments : List α) :
    (reorder header executable comments).length =
      header.length + executable.length + comments.length := by
  simp [reorder, Nat.add_assoc, Nat.add_comm]

theorem reorder_membership {α : Type} (item : α) (header executable comments : List α) :
    item ∈ reorder header executable comments ↔
      item ∈ header ∨ item ∈ executable ∨ item ∈ comments := by
  simp [reorder, or_comm]

theorem reorder_header_prefix {α : Type} (header executable comments : List α) :
    ∃ tail, reorder header executable comments = header ++ tail := by
  refine ⟨comments ++ executable, ?_⟩
  simp [reorder, List.append_assoc]

structure Binding where
  id : String
  name : String
  placement : String
  pid : Nat
  deriving DecidableEq, Repr

def updateBinding (old : Binding) (name placement : String) (pid : Nat)
    (modifyPlacement : Bool) : Binding :=
  { old with
    name := name
    pid := pid
    placement := if modifyPlacement then placement else old.placement }

theorem update_preserves_id (old : Binding) (name placement : String) (pid : Nat) (flag : Bool) :
    (updateBinding old name placement pid flag).id = old.id := by rfl

theorem disabled_placement_preserved (old : Binding) (name placement : String) (pid : Nat) :
    (updateBinding old name placement pid false).placement = old.placement := by rfl

theorem enabled_placement_replaced (old : Binding) (name placement : String) (pid : Nat) :
    (updateBinding old name placement pid true).placement = placement := by rfl

theorem binding_update_idempotent (old : Binding) (name placement : String) (pid : Nat) (flag : Bool) :
    updateBinding (updateBinding old name placement pid flag) name placement pid flag =
      updateBinding old name placement pid flag := by
  cases flag <;> rfl

#print axioms reorder_length
#print axioms reorder_membership
#print axioms reorder_header_prefix
#print axioms update_preserves_id
#print axioms disabled_placement_preserved
#print axioms enabled_placement_replaced
#print axioms binding_update_idempotent

end FlashForgeCore
