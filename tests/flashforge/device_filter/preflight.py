#!/usr/bin/env python3
"""Bounded pure-Python source and synthetic protocol checks, never native results."""
from __future__ import annotations
import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import unittest
sys.dont_write_bytecode=True

from controls import CASES, ASSERTIONS_BY_CASE, CAPTURES_BY_CASE, PROFILE_LINE, VARIANTS, mutated_source
from inventory import build_inventory
from observations import parse_observations
from support import HERE, ROOT, UNITS, TARGETS, digest
import run as native_runner


def synthetic_model_rows():
    # Deliberately synthetic values exercise only the transcript reader/gate.
    # This is not a native observation, a Lean execution or a saved run result.
    lines=[]
    for old in (0,1):
        for nxt in (0,1):
            for hit in (0,1):
                lines.append(f"MODEL_PRESS old={old} next={nxt} hit={hit} pressed={nxt} emitted=0")
    for pressed in (0,1):
        for hover in (0,1):
            for selected in (0,1):
                lines.append(f"MODEL_COLOR pressed={pressed} hover={hover} selected={selected} background=17 foreground=33")
    for stage,widths in (("empty","-"),("two_rows","160,80"),("cleared","-"),("readded_one","80"),("readded_two","80,160")):
        lines.append(f"MODEL_LAYOUT stage={stage} widths={widths} row_height=30 width=1 height=1")
    return lines


def synthetic_log(control=None):
    completed=len(CASES) if control is None else control['completed_cases']
    lines=["SYNTHETIC_PROTOCOL_TEST_ONLY",PROFILE_LINE,"NATIVE_ADMISSION mapped_items=2 unit_scale=1 pointer_outside=1"]
    serial=0
    for index,name in enumerate(CASES[:completed]):
        if index==1: lines.append("NATIVE_FONT glyph=8 dots=24 budget=170 retained=16 elided_width=187 short_width=80")
        for _ in range(CAPTURES_BY_CASE[index]):
            serial+=1; lines.append(f"CAPTURE serial={serial} role=synthetic width=180 height=30 paints_before=0 paints_after=1")
        lines.extend(["CASE "+name,f"CASE_ASSERTIONS {name} {ASSERTIONS_BY_CASE[index]}"])
    if control is not None:
        for _ in range(control['expected_capture_count']-serial):
            serial+=1; lines.append(f"CAPTURE serial={serial} role=synthetic width=180 height=30 paints_before=0 paints_after=1")
        lines.append("FAIL device_filter: 123: "+control['expected_assertion'])
    else:
        lines.extend(synthetic_model_rows())
        lines.extend(["NATIVE_DISMISS outside_click=1 hidden=1 layout_items=0 retained_children=2",
            "LIFECYCLE popup_expired=1 rows_expired=2 items_expired=2 host_expired=1 frame_expired=1",
            f"PASS device_filter cases={len(CASES)} assertions={sum(ASSERTIONS_BY_CASE)}"])
    return '\n'.join(lines)+'\n'


class SourceContracts(unittest.TestCase):
    def test_original_bodies_and_inactive_inventory(self):
        generated=build_inventory(); saved=json.loads((HERE/'source-obligations.json').read_text())
        self.assertEqual(generated,saved)
        self.assertEqual([f['explicit_bodies'] for f in saved['files']],[48,10,33,2,4,2])
        self.assertEqual(sum(saved['explicit_body_census'].values()),99)
        self.assertFalse(saved['complete_source_inventory'])
        self.assertEqual(saved['source_exclusions'],[]); self.assertEqual(saved['branch_exclusions'],[])
        ff=next(f for f in saved['files'] if f['path'].endswith('FFUtils.cpp'))
        self.assertEqual(sum(b['planned_lane']=='original_native_window_elision_dependency' for b in ff['obligations']),1)
        self.assertEqual([f['custom_scope_candidate'] for f in saved['files']],[True,True,True,True,False,False])

    def test_each_control_is_one_exact_original_body_edit(self):
        fixture=(HERE/'test_device_filter.cpp').read_text()
        self.assertEqual(len(VARIANTS),20)
        self.assertEqual(len({v['name'] for v in VARIANTS}),20)
        for control in VARIANTS:
            with self.subTest(control=control['name']):
                original=next(p for p in UNITS if p.name==control['unit']).read_text()
                changed=mutated_source(original,control)
                self.assertNotEqual(original,changed)
                self.assertEqual(len(changed)-len(original),len(control['after'])-len(control['before']))
                self.assertIn('CHECK('+control['expected_assertion']+');',fixture)
                self.assertFalse(control['instrumented'])
                self.assertLess(control['completed_cases'],len(CASES))
                with self.assertRaises(ValueError): mutated_source(original,dict(control,scope_count=7))
                with self.assertRaises(ValueError): mutated_source(original,dict(control,before='NO_SUCH_ORIGINAL_BODY_TEXT'))

    def test_sources_are_complete_and_delegated_helpers_exact(self):
        source=(HERE/'run.py').read_text()
        self.assertIn('sources = [*UNITS, HERE / "test_device_filter.cpp"]',source)
        self.assertIn('"-MD"',source); self.assertIn('"-Wl,--gc-sections"',source)
        self.assertIn('"-fprofile-update=atomic"',source)
        self.assertIn('ROOT / "src/slic3r/pchheader.hpp"',source)
        self.assertIn('original = next(source for source in UNITS',source)
        self.assertEqual((HERE/'capture.hpp').read_bytes(),(ROOT/'tests/flashforge/scroll_controls/capture.hpp').read_bytes())
        cpp=(HERE/'test_device_filter.cpp').read_text()
        self.assertNotIn('#define private',cpp); self.assertNotRegex(cpp,r'(?:\.|->)onPaint\s*\(')
        self.assertNotRegex(cpp,r'(?:\.|->)OnDismiss\s*\(')
        self.assertNotIn('new DeviceTypeFilterItem',cpp)
        self.assertIn('input.MouseMove(outside.x,outside.y) && input.MouseClick()',cpp)
        self.assertIn('wxEventLoop loop; wxEventLoopActivator active(&loop);',cpp)

    def test_model_pin_and_no_preparation_proof_claim(self):
        pin=json.loads((HERE/'contracts/TOOLCHAIN_PIN.json').read_text())
        self.assertEqual(pin['turbo_lean_commit'],'cf2b536909b0c2ef1ee006dcea66e55e3e287d3a')
        self.assertEqual((HERE/'contracts/lean-toolchain').read_text(),'leanprover/lean4:v4.35.0\n')
        model=(HERE/'contracts/DeviceFilterContracts.lean').read_text()
        self.assertEqual(len(re.findall(r'^theorem ',model,re.M)),8)
        self.assertEqual(len(re.findall(r'^#print axioms ',model,re.M)),8)
        self.assertNotRegex(model,r'\b(?:sorry|axiom|unsafe)\b')
        for path in HERE.rglob('*.py'): ast.parse(path.read_text())


class ExactOutputProtocol(unittest.TestCase):
    def test_synthetic_positive_protocol_only(self):
        self.assertEqual(len(native_runner.check_output(synthetic_log(),CASES)),13)

    def test_all_exact_synthetic_control_prefixes(self):
        for control in VARIANTS:
            with self.subTest(control=control['name']):
                result=native_runner.check_output(synthetic_log(control),CASES[:control['completed_cases']],control)
                self.assertEqual(result,'FAIL device_filter: 123: '+control['expected_assertion'])

    def test_control_wrong_assertion_is_rejected(self):
        for control in VARIANTS:
            with self.subTest(control=control['name']):
                text=synthetic_log(control).replace(control['expected_assertion']+'\n','different_assertion\n')
                with self.assertRaises(RuntimeError): native_runner.check_output(text,CASES[:control['completed_cases']],control)

    def test_control_framework_failure_is_not_semantic_rejection(self):
        control=VARIANTS[-1]
        for error in ('WX_ASSERT: synthetic','HARNESS_ERROR device_filter: synthetic','Gtk-CRITICAL synthetic','INTERRUPTED'):
            with self.subTest(error=error):
                with self.assertRaises(RuntimeError): native_runner.check_output(synthetic_log(control)+error+'\n',CASES[:control['completed_cases']],control)

    def test_incomplete_wrong_or_extra_case_census_rejects(self):
        text=synthetic_log()
        for bad in (text.replace('CASE '+CASES[0]+'\n',''),text.replace('CASE_ASSERTIONS '+CASES[0]+' 10','CASE_ASSERTIONS '+CASES[0]+' 11'),
                    text+'CASE_ASSERTIONS malformed\n',text.replace(PROFILE_LINE,'PROFILE wrong'),text.replace('NATIVE_FONT glyph=8','NATIVE_FONT glyph=0')):
            with self.assertRaises(RuntimeError): native_runner.check_output(bad,CASES)

    def test_missing_duplicate_stale_or_wrong_serial_capture_rejects(self):
        text=synthetic_log()
        line=next(line for line in text.splitlines() if line.startswith('CAPTURE '))
        for bad in (text.replace(line+'\n','',1),text+line+'\n',text.replace('paints_after=1','paints_after=0',1),text.replace('CAPTURE serial=1 ','CAPTURE serial=2 ',1)):
            with self.assertRaises(RuntimeError): native_runner.check_output(bad,CASES)

    def test_control_cannot_carry_any_pass_or_other_failure(self):
        control=VARIANTS[0]
        for extra in ('PASS device_filter cases=10 assertions=245','PASS unrelated','FAIL unrelated: 1: expression'):
            with self.assertRaises(RuntimeError): native_runner.check_output(synthetic_log(control)+extra+'\n',[],control)


class ObservationProtocol(unittest.TestCase):
    def test_reader_preserves_actual_values_instead_of_computing_success(self):
        result=parse_observations('\n'.join(synthetic_model_rows()))
        self.assertEqual(len(result['rows']),21)
        self.assertEqual(result['rows'][5]['emitted'],0)  # The model would return 1; reader preserves observation.
        self.assertEqual(result['rows'][-1]['width'],1)   # Deliberately not the model's 162.
        self.assertFalse(result['expected_results_computed_by_reader'])
        self.assertFalse(result['formal_verification_complete'])

    def test_incomplete_duplicate_reordered_observation_inputs_reject(self):
        rows=synthetic_model_rows()
        for bad in (rows[:-1],rows+[rows[0]],[rows[1],rows[0],*rows[2:]]):
            with self.assertRaises(ValueError): parse_observations('\n'.join(bad))

    def test_unknown_malformed_or_unbounded_rows_reject(self):
        rows='\n'.join(synthetic_model_rows())
        for bad in (rows+'\nMODEL_UNKNOWN 1',rows.replace('background=17','background=16777216',1),
                    rows.replace('widths=160,80','widths=5000,80',1),rows.replace('row_height=30','row_height=0',1),
                    rows.replace('emitted=0','emitted=-1',1)):
            with self.assertRaises(ValueError): parse_observations(bad)

    def test_inconsistent_measured_layout_inputs_reject(self):
        rows='\n'.join(synthetic_model_rows())
        for bad in (rows.replace('widths=80,160','widths=80,159'),rows.replace('stage=cleared widths=-','stage=cleared widths=80'),
                    rows.replace('stage=readded_one widths=80 row_height=30','stage=readded_one widths=80 row_height=31')):
            with self.assertRaises(ValueError): parse_observations(bad)


if __name__=='__main__':
    unittest.main(verbosity=2)
