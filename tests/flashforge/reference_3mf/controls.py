#!/usr/bin/env python3
"""Confirm native assertions reject three deliberately incorrect source oracles.

These are fixture-sensitivity checks, not production mutations or coverage.
Every control uses a separate counter prefix outside the admitted positive run.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    args = parser.parse_args()
    positive, build = args.positive.resolve(), args.build_dir.resolve()
    assert positive != build and not build.is_relative_to(positive)
    assert not build.exists() or not any(build.iterdir())
    build.mkdir(parents=True, exist_ok=True)
    source = json.loads((positive / 'RESULT.json').read_text())
    assert source['status'] == 'passed' and source['all_registered_cases_passed'] is True
    assert source['verification_complete'] is True
    binary = positive / 'reference_3mf_tests'
    assert digest(binary) == source['binary_sha256']
    oracle = json.loads((positive / 'oracle.json').read_text())
    originals = {case['id']: case for case in oracle['cases']}
    controls = [
        ('wrong_triangle_count', '3mf-consortium__box', 'native instanced triangle count equals independent XML graph count'),
        ('wrong_world_bound', '3mf-consortium__box', 'source-geometry minimum axis 0:'),
        ('wrong_filament_color', 'project-examples__kuwait', 'project setting matches literal source: filament_colour'),
    ]
    result = {'schema_version': 1, 'status': 'running', 'source_commit': source['source_commit'],
              'purpose': 'Assertion sensitivity to deliberately incorrect independent expectations',
              'production_mutations': False, 'coverage_credit_claimed': False,
              'positive_report_sha256': digest(positive / 'RESULT.json'),
              'positive_binary_sha256': digest(binary), 'controls': [],
              'fixture_files_sha256': {str(Path(__file__).relative_to(ROOT)): digest(__file__)}}
    for name, source_id, expected_error in controls:
        changed = copy.deepcopy(originals[source_id])
        if name == 'wrong_triangle_count': changed['expected']['instance_triangles'] += 1
        elif name == 'wrong_world_bound': changed['expected']['bbox_min'][0] += 1
        elif name == 'wrong_filament_color': changed['expected']['selected_project_settings']['filament_colour'][0] = '#ABCDEF'
        expected = build / (name + '.json'); expected.write_text(json.dumps(changed, indent=2) + '\n')
        actual_input = positive / 'reference-inputs' / changed['input']
        assert digest(actual_input) == changed['sha256']
        env = dict(os.environ, **source['environment'])
        env['GCOV_PREFIX'] = str(build / 'excluded-control-profiles' / name)
        command = [str(binary), name, 'full', str(actual_input), str(expected), str(build / 'data' / name)]
        log = build / (name + '.log')
        with log.open('w') as stream:
            stream.write(shlex.join(command) + '\n'); stream.flush()
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        reports = []
        for line in log.read_text(errors='replace').splitlines():
            if line.startswith('{'):
                try:
                    row = json.loads(line)
                    if row.get('case') == name: reports.append(row)
                except json.JSONDecodeError: pass
        report = reports[0] if len(reports) == 1 else None
        rejected = completed.returncode == 1 and report and report.get('status') == 'failed' \
                   and report.get('error', '').startswith(expected_error) \
                   and report.get('execution_profile_before') == source['execution_profile_required'] \
                   and report.get('execution_profile') == source['execution_profile_required']
        result['controls'].append({'name': name, 'source_id': source_id, 'command': command,
                                    'input_sha256': digest(actual_input), 'incorrect_oracle_sha256': digest(expected),
                                    'exit_code': completed.returncode, 'expected_assertion': expected_error,
                                    'status': 'rejected_by_expected_assertion' if rejected else 'failed_control',
                                    'report': report, 'log_sha256': digest(log),
                                    'counter_prefix': env['GCOV_PREFIX']})
        print(name, result['controls'][-1]['status'], flush=True)
    result['status'] = 'assertion_controls_passed' if all(c['status'] == 'rejected_by_expected_assertion' for c in result['controls']) else 'failed'
    result['artifact_sha256'] = {str(p.relative_to(build)): digest(p) for p in build.iterdir() if p.is_file()}
    (build / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')
    return 0 if result['status'] == 'assertion_controls_passed' else 1

if __name__ == '__main__':
    raise SystemExit(main())
