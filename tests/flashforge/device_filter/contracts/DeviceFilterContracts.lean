import Std

/-!
Independent finite models of the pinned public device-filter behavior.
Source preparation is not a proof result. The standard kernel and TurboLean must
execute later, followed by comparison with hash-bound native observations.
These definitions deliberately preserve the original behavior, including the
absence of a valid-flag check and press/hover priority over selection.
-/
namespace DeviceFilterContracts

def emitted (old next hit : Bool) : Nat :=
  if old != next && !next && hit then 1 else 0

def colors (pressed hover selected : Bool) : Nat × Nat :=
  if pressed || hover then (0xd9eaff, 0x333333)
  else if selected then (0x328dfb, 0xffffff)
  else (0xffffff, 0x333333)

def layout (widths : List Nat) (rowHeight : Nat) : Nat × Nat :=
  (widths.foldl Nat.max 0 + 2, widths.length * rowHeight + 2)

theorem identical_press_has_no_event (old hit : Bool) : emitted old old hit = 0 := by
  cases old <;> cases hit <;> decide

theorem outside_has_no_event (old next : Bool) : emitted old next false = 0 := by
  cases old <;> cases next <;> decide

theorem pressing_has_no_release_event (old hit : Bool) : emitted old true hit = 0 := by
  cases old <;> cases hit <;> decide

theorem inside_release_emits_once : emitted true false true = 1 := by decide

theorem pressed_color_has_priority (hover selected : Bool) :
    colors true hover selected = (0xd9eaff, 0x333333) := by
  cases hover <;> cases selected <;> decide

theorem hover_color_has_priority (selected : Bool) :
    colors false true selected = (0xd9eaff, 0x333333) := by
  cases selected <;> decide

theorem empty_layout_retains_border (height : Nat) : layout [] height = (2, 2) := by
  simp [layout]

theorem layout_height_counts_rows (widths : List Nat) (height : Nat) :
    (layout widths height).2 = widths.length * height + 2 := by rfl

#print axioms identical_press_has_no_event
#print axioms outside_has_no_event
#print axioms pressing_has_no_release_event
#print axioms inside_release_emits_once
#print axioms pressed_color_has_priority
#print axioms hover_color_has_priority
#print axioms empty_layout_retains_border
#print axioms layout_height_counts_rows

end DeviceFilterContracts
