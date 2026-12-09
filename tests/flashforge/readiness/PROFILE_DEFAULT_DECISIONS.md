# Unresolved profile-default decision catalog

**All 119 native unresolved default references remain open.** This catalog
makes the required product and process decisions explicit; it does not select
presets, change settings, widen compatibility lists, instantiate templates or
enroll dormant profiles.

The native receipt is the resource-repaired corpus at commit
`972c35754f693e00f4277327499d9137d739f5c9`, which has 82 valid and 119 unresolved
default references. The separate exact-settings census examines 54 of those
119 references. It finds zero unambiguous settings-preserving pointer repairs.
The already repaired Adventurer 3 Series 0.6 default is absent from this list.

## Decision inventory

| IDs | References | Recorded condition | Decision still needed |
| --- | --- | --- | --- |
| A01–A07 | 7 | Machine filament default names a template; several compatible products have equal compared settings | Identify the intended commercial product for each printer; concrete sets appear below |
| P01–P22 | 22 | Process default is incompatible; no compatible candidate has equal compared settings | Approve an intended process and its explicit setting differences before changing the reference |
| F01–F25 | 25 | Machine filament default names a template; no compatible candidate has equal compared settings | Identify and validate the intended material and printer-variant settings |
| T01 (single reference) | 1 | Process default names a non-instantiated template | Decide which concrete process should be a selectable default; no exact-settings census was made for this row |
| M01–M45 | 45 | Model material default names a non-instantiated template | Identify the intended selectable products for model setup |
| I01–I19 | 19 | Model material preset is instantiated but compatible with none of that model’s printer variants | Confirm intended product/model support before changing the declaration |
| Total | 119 | Every native unresolved reference appears once below | No product decision has been applied |

The 22 process and 25 machine-filament references marked **no equal-settings
candidate** are the 47 negative results of the existing census. The other seven
censused references are ambiguous. The remaining 65 native obligations were
not part of that equivalence census; this catalog does not extend its findings
to them.

Paths in the obligation tables are relative to `resources/profiles/` and retain
their exact spelling and case. Each section specifies its exact JSON field.
Machine filament arrays have one item, at index 0. Model `default_materials`
fields are semicolon-delimited strings; their item numbers below are one-based,
not JSON array indices. The source column identifies the affected profile and,
where different, the ancestor that declares the field.

## A. Seven machine-filament defaults with ambiguous products

**Field:** `default_filament_profile[0]`.
**Native reason for every row:** `not an instantiated system preset`.

The named default is an inheritance template. Every product in the indicated
set is a manifest-declared instantiated compatible descendant with equal
compared settings and the same inherited `filament_id`. Neither the template
name nor that shared ID chooses a commercial material. One product choice can
cover several rows only if that is the intended product policy for all those
printers; the catalog makes no such assumption.

| ID | Affected source JSON | Requested preset | Concrete product choices |
| --- | --- | --- | --- |
| A01 | `Flashforge/machine/Flashforge Adventurer 5M 0.4 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A02 | `Flashforge/machine/Flashforge Adventurer 5M 0.6 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A03 | `Flashforge/machine/Flashforge Adventurer 5M 0.8 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A04 | `Flashforge/machine/Flashforge Adventurer 5M Pro 0.4 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A05 | `Flashforge/machine/Flashforge Adventurer 5M Pro 0.6 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A06 | `Flashforge/machine/Flashforge Adventurer 5M Pro 0.8 Nozzle.json` | `Flashforge Generic PLA` | Set A: 8 choices; ambiguous |
| A07 | `Flashforge/machine/Flashforge Guider 3 Ultra 0.4 Nozzle.json` | `Flashforge Generic PLA @G3U` | Set B: 10 choices; ambiguous |

### Product set A: 8 exact preset names

- `Flashforge HS PLA`
- `Flashforge PLA Basic`
- `Flashforge PLA Color Change`
- `Flashforge PLA Galaxy`
- `Flashforge PLA Luminous`
- `Flashforge PLA Metal`
- `Flashforge PLA Pro`
- `Flashforge PLA Sparkle`

### Product set B: 10 exact preset names

- `Flashforge HS PLA @G3U`
- `Flashforge PLA Basic @G3U`
- `Flashforge PLA Color Change @G3U`
- `Flashforge PLA Galaxy @G3U`
- `Flashforge PLA Luminous @G3U`
- `Flashforge PLA Matte @G3U`
- `Flashforge PLA Metal @G3U`
- `Flashforge PLA Pro @G3U`
- `Flashforge PLA Silk @G3U`
- `Flashforge PLA Sparkle @G3U`

These names are taken from JSON `name` values, not guessed from filenames.
For the G3U Silk candidate, the exact file is
`resources/profiles/Flashforge/filament/Flashforge PLA Silk  @G3U.json`
(two spaces before `@G3U`); its preset name has one space.

## P. Twenty-two incompatible process defaults with no equal-settings candidate

**Field:** `default_print_profile`.
**Native reason for every row:** `incompatible with printer`.
**Equivalence result for every row:** **no equal-settings compatible candidate**.

The candidate counts below come from the recorded explicit compatibility-list
or unrestricted-list comparisons. Standard labels, equal layer height and
inheritance alone did not establish equivalent configured print settings.
Changing any of these defaults therefore requires a deliberate process choice.

| ID | Affected source JSON / declaring ancestor | Requested preset | Compatible candidates compared | Result |
| --- | --- | --- | --- | --- |
| P01 | `Custom/machine/MyKlipper 0.2 nozzle.json`; inherits this field from `Custom/machine/fdm_klipper_common.json` | `0.20mm Standard @MyKlipper` | 4 | No equal-settings candidate |
| P02 | `Custom/machine/MyToolChanger 0.2 nozzle.json`; inherits this field from `Custom/machine/fdm_toolchanger_common.json` | `0.20mm Standard @MyToolChanger` | 4 | No equal-settings candidate |
| P03 | `Flashforge/machine/FlashForge AD5X 0.25 nozzle.json` | `0.12mm Standard @Flashforge AD5M 0.25 Nozzle` | 3 | No equal-settings candidate |
| P04 | `Flashforge/machine/Flashforge AD5X 0.4 nozzle.json` | `0.20mm Standard @Flashforge AD5M Pro 0.4 Nozzle` | 3 | No equal-settings candidate |
| P05 | `Flashforge/machine/Flashforge AD5X 0.6 nozzle.json` | `0.30mm Standard @Flashforge AD5M Pro 0.6 Nozzle` | 3 | No equal-settings candidate |
| P06 | `Flashforge/machine/Flashforge AD5X 0.8 nozzle.json` | `0.40mm Standard @Flashforge AD5M Pro 0.8 Nozzle` | 3 | No equal-settings candidate |
| P07 | `Flashforge/machine/Flashforge Adventurer A5 0.25 nozzle.json` | `0.12mm Standard @Flashforge AD5M Pro 0.25 Nozzle` | 5 | No equal-settings candidate |
| P08 | `Flashforge/machine/Flashforge Adventurer A5 0.4 nozzle.json` | `0.20mm Standard @Flashforge AD5M Pro 0.4 Nozzle` | 3 | No equal-settings candidate |
| P09 | `Flashforge/machine/Flashforge Adventurer A5 0.6 nozzle.json` | `0.30mm Standard @Flashforge AD5M Pro 0.6 Nozzle` | 3 | No equal-settings candidate |
| P10 | `Flashforge/machine/Flashforge Adventurer A5 0.8 nozzle.json` | `0.40mm Standard @Flashforge AD5M Pro 0.8 Nozzle` | 3 | No equal-settings candidate |
| P11 | `Flashforge/machine/Flashforge Guider4 0.25 nozzle.json` | `0.12mm Standard @Flashforge AD5M Pro 0.25 Nozzle` | 3 | No equal-settings candidate |
| P12 | `Flashforge/machine/Flashforge Guider4 0.4 HF nozzle.json` | `0.20mm Standard @Flashforge G3U 0.4 Nozzle` | 4 | No equal-settings candidate |
| P13 | `Flashforge/machine/Flashforge Guider4 0.4 nozzle.json` | `0.20mm Standard @Flashforge AD5M Pro 0.4 Nozzle` | 3 | No equal-settings candidate |
| P14 | `Flashforge/machine/Flashforge Guider4 0.6 HF nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 4 | No equal-settings candidate |
| P15 | `Flashforge/machine/Flashforge Guider4 0.6 nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 4 | No equal-settings candidate |
| P16 | `Flashforge/machine/Flashforge Guider4 0.8 HF nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 3 | No equal-settings candidate |
| P17 | `Flashforge/machine/Flashforge Guider4 Pro 0.25 nozzle.json` | `0.12mm Standard @Flashforge AD5M Pro 0.25 Nozzle` | 3 | No equal-settings candidate |
| P18 | `Flashforge/machine/Flashforge Guider4 Pro 0.4 HF nozzle.json` | `0.20mm Standard @Flashforge G3U 0.4 Nozzle` | 4 | No equal-settings candidate |
| P19 | `Flashforge/machine/Flashforge Guider4 Pro 0.4 nozzle.json` | `0.20mm Standard @Flashforge AD5M Pro 0.4 Nozzle` | 4 | No equal-settings candidate |
| P20 | `Flashforge/machine/Flashforge Guider4 Pro 0.6 HF nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 4 | No equal-settings candidate |
| P21 | `Flashforge/machine/Flashforge Guider4 Pro 0.6 nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 4 | No equal-settings candidate |
| P22 | `Flashforge/machine/Flashforge Guider4 Pro 0.8 HF nozzle.json` | `0.30mm Standard @Flashforge G3U 0.6 Nozzle` | 3 | No equal-settings candidate |

The two Custom 0.2-nozzle rows inherit their defaults from shared templates;
editing those ancestors would also affect their other descendants. The existing
census also records concrete differences for similarly named compatible
processes. For example, Adventurer A5 0.25 has a Standard 0.12 mm candidate with
three differing configured settings, including `infill_wall_overlap` from
`50%` to `15%`. This is evidence of a behavior change, not a proposed replacement.
Full candidate names, differences and value witnesses remain in the census.

## F. Twenty-five machine-filament defaults with no equal-settings candidate

**Field:** `default_filament_profile[0]`.
**Native reason for every row:** `not an instantiated system preset`.
**Equivalence result for every row:** **no equal-settings compatible candidate**.

A product name or material family is not sufficient to preserve the supplied
settings. These rows require a material choice and validation of the intended
printer variant. No nearest-material recommendation is inferred.

| ID | Affected source JSON | Requested preset | Result |
| --- | --- | --- | --- |
| F01 | `Flashforge/machine/FlashForge AD5X 0.25 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F02 | `Flashforge/machine/Flashforge AD5X 0.4 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F03 | `Flashforge/machine/Flashforge AD5X 0.6 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F04 | `Flashforge/machine/Flashforge AD5X 0.8 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F05 | `Flashforge/machine/Flashforge Adventurer 5M 0.25 Nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F06 | `Flashforge/machine/Flashforge Adventurer 5M Pro 0.25 Nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F07 | `Flashforge/machine/Flashforge Adventurer A5 0.25 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F08 | `Flashforge/machine/Flashforge Adventurer A5 0.4 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F09 | `Flashforge/machine/Flashforge Adventurer A5 0.6 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F10 | `Flashforge/machine/Flashforge Adventurer A5 0.8 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F11 | `Flashforge/machine/Flashforge Guider 2s 0.4 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F12 | `Flashforge/machine/Flashforge Guider 3 Ultra 0.6 Nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F13 | `Flashforge/machine/Flashforge Guider 3 Ultra 0.8 Nozzle.json` | `Flashforge Generic PLA @G3U 0.8 Nozzle` | No equal-settings candidate |
| F14 | `Flashforge/machine/Flashforge Guider4 0.25 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F15 | `Flashforge/machine/Flashforge Guider4 0.4 HF nozzle.json` | `Flashforge Generic PLA @G3U` | No equal-settings candidate |
| F16 | `Flashforge/machine/Flashforge Guider4 0.4 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F17 | `Flashforge/machine/Flashforge Guider4 0.6 HF nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F18 | `Flashforge/machine/Flashforge Guider4 0.6 nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F19 | `Flashforge/machine/Flashforge Guider4 0.8 HF nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F20 | `Flashforge/machine/Flashforge Guider4 Pro 0.25 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F21 | `Flashforge/machine/Flashforge Guider4 Pro 0.4 HF nozzle.json` | `Flashforge Generic PLA @G3U` | No equal-settings candidate |
| F22 | `Flashforge/machine/Flashforge Guider4 Pro 0.4 nozzle.json` | `Flashforge Generic PLA` | No equal-settings candidate |
| F23 | `Flashforge/machine/Flashforge Guider4 Pro 0.6 HF nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F24 | `Flashforge/machine/Flashforge Guider4 Pro 0.6 nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |
| F25 | `Flashforge/machine/Flashforge Guider4 Pro 0.8 HF nozzle.json` | `Flashforge Generic PLA @G3U 0.6 Nozzle` | No equal-settings candidate |

## T. One process default that names an inheritance template

**Field:** `default_print_profile`.
The native reason is `not an instantiated system preset`. This row was not in
the 54-reference equivalence census, so no candidate-equivalence conclusion is
claimed. The decision is whether the intended default should name a supported
instantiated process or remain unspecified until one is chosen; no template is
instantiated by this catalog.

| ID | Affected source JSON | Requested preset | Reason |
| --- | --- | --- | --- |
| T01 | `Flashforge/machine/Flashforge Guider 2s 0.4 nozzle.json` | `0.20mm Standard @Flashforge Guider 2s 0.4 nozzle` | Template; not instantiated |

## M. Forty-five model material defaults that name inheritance templates

**Field:** `default_materials`.
**Native reason for every row:** `not an instantiated system preset`.

Each item below is a separate model-setup obligation. Repeated templates across
models may be reviewed together, but a selectable descendant must still match
the intended product and supported printer variants. These 45 references have
no exact-settings candidate census in the retained evidence. The seven
machine-specific ambiguities in section A do not decide these model-level rows.

| ID | Model source JSON | String item | Requested preset | Reason |
| --- | --- | --- | --- | --- |
| M01 | `Flashforge/machine/Flashforge AD5X.json` | 1 | `Flashforge Generic ABS` | Template; not instantiated |
| M02 | `Flashforge/machine/Flashforge AD5X.json` | 2 | `Flashforge Generic PETG` | Template; not instantiated |
| M03 | `Flashforge/machine/Flashforge AD5X.json` | 3 | `Flashforge Generic PLA` | Template; not instantiated |
| M04 | `Flashforge/machine/Flashforge Adventurer 3 Series.json` | 1 | `Flashforge ABS` | Template; not instantiated |
| M05 | `Flashforge/machine/Flashforge Adventurer 5M.json` | 1 | `Flashforge Generic ABS` | Template; not instantiated |
| M06 | `Flashforge/machine/Flashforge Adventurer 5M.json` | 2 | `Flashforge Generic PETG` | Template; not instantiated |
| M07 | `Flashforge/machine/Flashforge Adventurer 5M.json` | 3 | `Flashforge Generic PLA` | Template; not instantiated |
| M08 | `Flashforge/machine/Flashforge Adventurer 5M Pro.json` | 1 | `Flashforge Generic ABS` | Template; not instantiated |
| M09 | `Flashforge/machine/Flashforge Adventurer 5M Pro.json` | 2 | `Flashforge Generic PETG` | Template; not instantiated |
| M10 | `Flashforge/machine/Flashforge Adventurer 5M Pro.json` | 3 | `Flashforge Generic PLA` | Template; not instantiated |
| M11 | `Flashforge/machine/Flashforge Adventurer A5.json` | 1 | `Flashforge Generic ABS` | Template; not instantiated |
| M12 | `Flashforge/machine/Flashforge Adventurer A5.json` | 2 | `Flashforge Generic PETG` | Template; not instantiated |
| M13 | `Flashforge/machine/Flashforge Adventurer A5.json` | 3 | `Flashforge Generic PLA` | Template; not instantiated |
| M14 | `Flashforge/machine/Flashforge Guider 2s.json` | 1 | `Flashforge Generic PVA` | Template; not instantiated |
| M15 | `Flashforge/machine/Flashforge Guider 2s.json` | 2 | `Flashforge Generic HIPS` | Template; not instantiated |
| M16 | `Flashforge/machine/Flashforge Guider 2s.json` | 3 | `Flashforge Generic PETG-CF @G3U` | Template; not instantiated |
| M17 | `Flashforge/machine/Flashforge Guider 2s.json` | 4 | `Flashforge Generic PETG @G3U` | Template; not instantiated |
| M18 | `Flashforge/machine/Flashforge Guider 2s.json` | 5 | `Flashforge Generic PLA-CF @G3U` | Template; not instantiated |
| M19 | `Flashforge/machine/Flashforge Guider 2s.json` | 6 | `Flashforge Generic PLA @G3U` | Template; not instantiated |
| M20 | `Flashforge/machine/Flashforge Guider 2s.json` | 7 | `Flashforge Generic ASA @G3U` | Template; not instantiated |
| M21 | `Flashforge/machine/Flashforge Guider 2s.json` | 8 | `Flashforge Generic ABS @G3U` | Template; not instantiated |
| M22 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 1 | `Flashforge Generic PVA` | Template; not instantiated |
| M23 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 2 | `Flashforge Generic HIPS` | Template; not instantiated |
| M24 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 3 | `Flashforge Generic PETG-CF @G3U` | Template; not instantiated |
| M25 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 4 | `Flashforge Generic PETG @G3U` | Template; not instantiated |
| M26 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 5 | `Flashforge Generic PLA-CF @G3U` | Template; not instantiated |
| M27 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 6 | `Flashforge Generic PLA @G3U` | Template; not instantiated |
| M28 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 7 | `Flashforge Generic ASA @G3U` | Template; not instantiated |
| M29 | `Flashforge/machine/Flashforge Guider 3 Ultra.json` | 8 | `Flashforge Generic ABS @G3U` | Template; not instantiated |
| M30 | `Flashforge/machine/Flashforge Guider4.json` | 1 | `Flashforge Generic PVA` | Template; not instantiated |
| M31 | `Flashforge/machine/Flashforge Guider4.json` | 2 | `Flashforge Generic HIPS` | Template; not instantiated |
| M32 | `Flashforge/machine/Flashforge Guider4.json` | 3 | `Flashforge Generic PETG-CF @G3U` | Template; not instantiated |
| M33 | `Flashforge/machine/Flashforge Guider4.json` | 4 | `Flashforge Generic PETG @G3U` | Template; not instantiated |
| M34 | `Flashforge/machine/Flashforge Guider4.json` | 5 | `Flashforge Generic PLA-CF @G3U` | Template; not instantiated |
| M35 | `Flashforge/machine/Flashforge Guider4.json` | 6 | `Flashforge Generic PLA @G3U` | Template; not instantiated |
| M36 | `Flashforge/machine/Flashforge Guider4.json` | 7 | `Flashforge Generic ASA @G3U` | Template; not instantiated |
| M37 | `Flashforge/machine/Flashforge Guider4.json` | 8 | `Flashforge Generic ABS @G3U` | Template; not instantiated |
| M38 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 1 | `Flashforge Generic PVA` | Template; not instantiated |
| M39 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 2 | `Flashforge Generic HIPS` | Template; not instantiated |
| M40 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 3 | `Flashforge Generic PETG-CF @G3U` | Template; not instantiated |
| M41 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 4 | `Flashforge Generic PETG @G3U` | Template; not instantiated |
| M42 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 5 | `Flashforge Generic PLA-CF @G3U` | Template; not instantiated |
| M43 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 6 | `Flashforge Generic PLA @G3U` | Template; not instantiated |
| M44 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 7 | `Flashforge Generic ASA @G3U` | Template; not instantiated |
| M45 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 8 | `Flashforge Generic ABS @G3U` | Template; not instantiated |

## I. Nineteen instantiated model materials with no compatible model variant

**Field:** `default_materials`.
**Native reason for every row:** `incompatible with printer`.

The native model check found no compatible declared printer variant for any
item below. The repeated FusRock and Polymaker products can be reviewed by
product family, but each model declaration remains an independent obligation.
The evidence does not authorize widening `compatible_printers` or substituting
a different material. These 19 rows were not part of the equivalence census.

| ID | Model source JSON | String item | Requested preset | Reason |
| --- | --- | --- | --- | --- |
| I01 | `Flashforge/machine/Flashforge Guider 2s.json` | 11 | `FusRock Generic NexPA-CF25` | No compatible model variant |
| I02 | `Flashforge/machine/Flashforge Guider 2s.json` | 12 | `FusRock Generic S-Multi` | No compatible model variant |
| I03 | `Flashforge/machine/Flashforge Guider 2s.json` | 13 | `FusRock Generic S-PAHT` | No compatible model variant |
| I04 | `Flashforge/machine/Flashforge Guider 2s.json` | 14 | `Polymaker Generic CoPA` | No compatible model variant |
| I05 | `Flashforge/machine/Flashforge Guider 2s.json` | 15 | `Polymaker Generic S1` | No compatible model variant |
| I06 | `Flashforge/machine/Flashforge Guider4.json` | 9 | `FusRock Generic PET-CF` | No compatible model variant |
| I07 | `Flashforge/machine/Flashforge Guider4.json` | 10 | `FusRock Generic PAHT-CF` | No compatible model variant |
| I08 | `Flashforge/machine/Flashforge Guider4.json` | 11 | `FusRock Generic NexPA-CF25` | No compatible model variant |
| I09 | `Flashforge/machine/Flashforge Guider4.json` | 12 | `FusRock Generic S-Multi` | No compatible model variant |
| I10 | `Flashforge/machine/Flashforge Guider4.json` | 13 | `FusRock Generic S-PAHT` | No compatible model variant |
| I11 | `Flashforge/machine/Flashforge Guider4.json` | 14 | `Polymaker Generic CoPA` | No compatible model variant |
| I12 | `Flashforge/machine/Flashforge Guider4.json` | 15 | `Polymaker Generic S1` | No compatible model variant |
| I13 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 9 | `FusRock Generic PET-CF` | No compatible model variant |
| I14 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 10 | `FusRock Generic PAHT-CF` | No compatible model variant |
| I15 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 11 | `FusRock Generic NexPA-CF25` | No compatible model variant |
| I16 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 12 | `FusRock Generic S-Multi` | No compatible model variant |
| I17 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 13 | `FusRock Generic S-PAHT` | No compatible model variant |
| I18 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 14 | `Polymaker Generic CoPA` | No compatible model variant |
| I19 | `Flashforge/machine/Flashforge Guider4 Pro.json` | 15 | `Polymaker Generic S1` | No compatible model variant |

## Evidence, scope and review limits

The authoritative native list is
[resource-repair-unresolved-defaults.json](../repairs/profile_metadata/evidence/resource-repair-unresolved-defaults.json).
Its paired
[resource-repair-corpus-results.json](../repairs/profile_metadata/evidence/resource-repair-corpus-results.json)
records the corpus hashes and 82 valid / 119 unresolved result. The exact-settings
findings come from
[summary.json](../profile_contracts/default_pointers/summary.json) and
[census.json.gz](../profile_contracts/default_pointers/census.json.gz).

The census compared 1,696 eligible candidates drawn from 140 instantiated
processes and 532 instantiated filaments. All 1,638 unequal comparisons have
an explicit differing-value witness in a declared print option; the 58 equal
comparisons are precisely the seven ambiguous references above. “Equal” means
equal inherited configured JSON after the recorded metadata/UI exclusions.
Value types and missing fields remain significant. This is not normalized
`DynamicPrintConfig` equality, implicit-option-default evaluation, compatibility
expression execution, native runtime alias-exclusion evaluation, or print
quality validation. The compatibility pool conservatively includes unrestricted
global-library profiles; later native exclusions can remove a candidate, not
create an absent configured-settings equality.

The APK reversing cross-check supplies public-source provenance, not a product
decision. Within the census’s 719 source paths, 677 current payloads match
recovered public inputs, 612 match recipe leaves, and 560 complete ordered
inheritance chains match. The source-closure archive is pinned to SHA-256
`af3ddde18f62c063cf33dcf12785f213a36ac57cc1dc453b22600688b3da73ae`.
The catalog uses no APK target overrides or proprietary payloads. A public
input or chain match does not establish which commercial material should be
the default.

The repaired native loading path continues to suppress unresolved defaults and
report their reasons. This catalog preserves that state. It adds no execution
coverage and does not turn the unresolved references into valid declarations.

### Catalog reconciliation

This document was joined to the existing receipts without rerunning the
exhaustive census or native tests. All 119 distinct native
`(vendor, owner, field, requested preset)` tuples map to exactly one obligation
row; all 54 census tuples map to the matching subset. The 43 affected source
profiles and the two additional declaring ancestors match the native receipt’s
file hashes. The 18 distinct equal-settings product files match the census
hashes. Requested names are present in the exact field or indicated ancestor;
the model-string item numbers were checked against the source strings.

No JSON profile, compatibility declaration, manifest or retained result file
was changed. The original sixteen-witness reports and all 40 dormant profiles
remain as recorded.

Pinned input identities:

| Input | SHA-256 |
| --- | --- |
| `resource-repair-unresolved-defaults.json` | `b80b5802c208e2ebd09e23e61a26ee5de0ce10ad39a8a727031c1c40c6705e8d` |
| `resource-repair-corpus-results.json` | `3468b159ddf441ae1b44154c96d3b83da59b5baadbd3d82eb8b64b973eb19bb2` |
| `summary.json` | `dbb9b044a8146542cf56a4bd0194cd707a616588457ca3da2cd886c88faf8b53` |
| `census.json.gz` | `ad2843b268c9147088c78e8f1c8caa9badc934b2111d9ee9220c5c44673d5f71` |
