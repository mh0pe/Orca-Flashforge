#!/usr/bin/env python3
"""Verify seven independent laws, eight native files and 432 original binding updates."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DECLARATIONS = ['reorder_length', 'reorder_membership', 'reorder_header_prefix',
                'update_preserves_id', 'disabled_placement_preserved',
                'enabled_placement_replaced', 'binding_update_idempotent']


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive-run', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--turbo-lean', type=Path, required=True)
    parser.add_argument('--turbo-source', type=Path, required=True)
    parser.add_argument('--lean', default='lean')
    parser.add_argument('--lake', default='lake')
    args = parser.parse_args()
    positive_dir, build = args.positive_run.resolve(), args.build_dir.resolve()
    positive_file = positive_dir / 'RESULT.json'
    positive = json.loads(positive_file.read_text())
    require(positive['status'] == 'passed' and positive['all_registered_cases_passed'], 'Full fresh positive suite must pass first')
    require(digest(positive_dir / 'core_tests') == positive['binary_sha256'], 'Positive binary identity changed')
    require(digest(positive_dir / 'fixture-source.cpp') == positive['fixture_source_sha256'], 'Positive fixture snapshot identity changed')
    require(digest(HERE.parent / 'test_core.cpp') == positive['fixture_source_sha256'], 'Native fixture changed')
    subprocess.run(['git', 'diff', '--exit-code', positive['source_commit'], '--', 'src'], cwd=ROOT, check=True)
    native_sources = ['src/libslic3r/AppConfig.cpp', 'src/libslic3r/AppConfig.hpp',
                      'src/libslic3r/GCode.cpp', 'src/libslic3r/GCode.hpp']
    for path in native_sources:
        require(digest(ROOT / path) == positive['source_sha256'][path], 'Native contract source changed')
    require(not build.exists() or not any(build.iterdir()), 'Use a fresh empty evidence directory')
    build.mkdir(parents=True, exist_ok=True)
    pin = json.loads((HERE / 'TOOLCHAIN_PIN.json').read_text())
    expected = pin.get('commit', pin.get('turbo_lean_commit'))
    require(expected == 'cf2b536909b0c2ef1ee006dcea66e55e3e287d3a', 'Unexpected TurboLean pin schema or value')
    actual = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=args.turbo_source, text=True).strip()
    require(actual == expected, 'TurboLean checkout does not match the public pin')
    require(not subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=args.turbo_source).strip(), 'TurboLean tracked source is modified')
    version = subprocess.check_output([args.lean, '--version'], text=True).strip()
    require('version 4.35.0,' in version, 'Lean version must match lean-toolchain')
    env = dict(os.environ)
    env['TURBO_LEAN_HOME'] = str(build / 'turbo-cas')
    env['DO_NOT_TRACK'] = '1'
    result = {'schema_version': 1, 'status': 'running', 'source_commit': positive['source_commit'],
              'positive_result': str(positive_file), 'positive_result_sha256': digest(positive_file),
              'positive_binary_sha256': positive['binary_sha256'],
              'native_report_sha256': digest(positive_file), 'native_binary_sha256': positive['binary_sha256'],
              'native_test_sha256': positive['fixture_source_sha256'],
              'turbo_lean_commit': actual, 'turbo_lean_binary_sha256': digest(args.turbo_lean),
              'lean_version': version, 'kernel_engine': 'standard', 'steps': [], 'theorems': [],
              'oracle_execution': 'Lean 4.35.0 --run interpreter executing the independent source model',
              'native_comparisons': [], 'universal_cpp_refinement_proved': False,
              'binding_model_differentially_compared': False, 'whole_custom_scope_coverage_claimed': False,
              'scope': 'Independent Lean laws plus eight finite native cache outputs and 432 bounded native binding updates. These comparisons do not establish universal C++ refinement.'}
    proof_sources = [HERE / 'CoreContracts.lean', HERE / 'Oracle.lean', HERE / 'lakefile.toml',
                     HERE / 'lean-toolchain', HERE / 'TOOLCHAIN_PIN.json', Path(__file__)]
    (build / 'source-snapshot').mkdir()
    for source in proof_sources:
        shutil.copy2(source, build / source.name)
        shutil.copy2(source, build / 'source-snapshot' / source.name)
    result['source_sha256'] = {path: positive['source_sha256'][path] for path in native_sources}
    result['proof_source_sha256'] = {source.name: digest(build / source.name) for source in proof_sources}
    result['fixture_files_sha256'] = {str(source.relative_to(ROOT)): digest(source) for source in proof_sources}

    def save():
        (build / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')

    def run(name, command, timeout=300):
        started = time.monotonic()
        completed = subprocess.run(command, cwd=HERE, env=env, capture_output=True, text=True, timeout=timeout)
        stdout, stderr = build / (name + '.stdout'), build / (name + '.stderr')
        stdout.write_text(completed.stdout)
        stderr.write_text(completed.stderr)
        result['steps'].append({'name': name, 'command': list(map(str, command)), 'exit_code': completed.returncode,
                                'seconds': round(time.monotonic() - started, 3),
                                'stdout': str(stdout), 'stdout_sha256': digest(stdout),
                                'stderr': str(stderr), 'stderr_sha256': digest(stderr)})
        save()
        return completed

    try:
        require(run('lake-build', [args.lake, 'build', 'CoreContracts']).returncode == 0, 'Lean contract compilation failed')
        audit = run('axiom-audit', [args.lake, 'env', args.lean, 'CoreContracts.lean'])
        require(audit.returncode == 0, 'Fresh axiom audit did not compile the contract source')
        audited = {}
        for line in audit.stdout.splitlines():
            match = re.fullmatch(r"'FlashForgeCore\.([A-Za-z_]+)' (?:does not depend on any axioms|depends on axioms: \[(.*)\])", line.strip())
            if match:
                require(match.group(1) not in audited, 'Duplicate axiom audit entry')
                axioms = [entry.strip() for entry in (match.group(2) or '').split(',') if entry.strip()]
                require(set(axioms).issubset({'propext', 'Classical.choice', 'Quot.sound'}), 'Unexpected axiom or sorryAx in contract')
                audited[match.group(1)] = axioms
        require(set(audited) == set(DECLARATIONS), 'Fresh axiom audit does not cover the exact seven declarations')
        result['fresh_axiom_audit'] = audited
        result['axiom_audit'] = {'sorry_absent': True,
                                'allowed_axioms': ['propext', 'Classical.choice', 'Quot.sound'],
                                'declarations': audited}
        for name in DECLARATIONS:
            declaration = 'FlashForgeCore.' + name
            command = [str(args.turbo_lean.resolve()), '--json', '--no-daemon', 'check', 'CoreContracts.lean',
                       '--decl', declaration, '--project-dir', str(HERE), '--kernel', 'standard', '--timeout', '180']
            checked = run(name, command)
            require(checked.returncode == 0, 'TurboLean failed: ' + declaration)
            report = json.loads(checked.stdout)
            require(report.get('status') == 'theorem_verified', 'Theorem was not freshly verified')
            require(report.get('decl') == declaration, 'TurboLean declaration identity mismatch')
            require(report.get('kernel_engine') == 'standard', 'Wrong proof kernel')
            # This public tool emits the explicit sorry fields only in its
            # --allow-sorry mode. Our strict invocation never sets that flag.
            require(not report.get('allow_sorry', False), 'Unexpected permissive sorry mode')
            require(report.get('used_sorry', False) is False and report.get('sorry_count', 0) == 0, 'Proof admits sorry')
            result['theorems'].append(report)
            save()
        oracle = run('lean-oracle', [args.lake, 'env', args.lean, '--run', 'Oracle.lean'])
        require(oracle.returncode == 0, 'Independent Lean oracle failed')
        rows = json.loads(oracle.stdout)
        expected_paths = {'cache_plain_and_newlines/plain.gcode', 'cache_reordering/ordered.gcode',
                          *{'cache_marker_boundaries/markers-' + str(index) for index in range(4)},
                          'cache_marker_boundaries/end-markers', 'cache_format_error/format-error.gcode',
                          'binding_oracle_corpus/bindings.json'}
        require(len(rows) == 9 and {row['path'] for row in rows} == expected_paths, 'Oracle corpus identity mismatch')
        for row in rows:
            relative = Path(row['path'])
            require(not relative.is_absolute() and '..' not in relative.parts, 'Unexpected oracle path')
            output = positive_dir / 'data' / relative
            artifact_key = str(output.relative_to(positive_dir))
            require(artifact_key in positive.get('artifact_sha256', {}), 'Native output was not bound to the positive execution')
            require(digest(output) == positive['artifact_sha256'][artifact_key], 'Native output changed after the positive execution')
            comparison = {'path': row['path'], 'native_artifact': artifact_key, 'actual_sha256': digest(output),
                          'expected_sha256': hashlib.sha256(row['contents'].encode()).hexdigest(),
                          'comparison': row['comparison'], 'matches': True}
            if row['path'] == 'binding_oracle_corpus/bindings.json':
                require(row.get('comparison') == 'json', 'Binding comparisons must use JSON values')
                expected_bindings = json.loads(row['contents'])
                require(len(expected_bindings) == 432, 'Independent binding input census changed')
                expected_canonical = json.dumps(expected_bindings, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
                actual_canonical = json.dumps(json.loads(output.read_bytes()), ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
                require(actual_canonical == expected_canonical, 'Native bindings differ from independent Lean model')
                comparison['canonical_sha256'] = hashlib.sha256(actual_canonical).hexdigest()
                comparison['binding_rows'] = 432
                result['binding_model_differentially_compared'] = True
                result['native_binding_cases'] = 432
            else:
                require(row.get('comparison') == 'bytes', 'Cache comparisons must preserve exact output bytes')
                require(output.read_bytes() == row['contents'].encode(), 'Native output differs from Lean oracle: ' + row['path'])
            result['native_comparisons'].append(comparison)
        result['differential'] = {'kind': 'native-file-corpus-v1', 'comparisons': 440,
                                  'cache_file_comparisons': 8, 'binding_row_comparisons': 432, 'mismatches': 0,
                                  'lean_stdout_sha256': digest(build / 'lean-oracle.stdout'),
                                  'native_files': result['native_comparisons']}
        false = build / 'FalseOrder.lean'
        false.write_text('import CoreContracts\nexample : FlashForgeCore.reorder ["H"] ["E"] ["C"] = ["H", "E", "C"] := by decide\n')
        rejected = run('false-order-control', [args.lake, 'env', args.lean, str(false)])
        diagnostic = rejected.stdout + rejected.stderr
        require(rejected.returncode != 0 and 'false' in diagnostic.lower() and 'reorder' in diagnostic, 'False order theorem was not rejected for the expected proposition')
        result['false_theorem_rejected'] = True
        negative_project = build / 'sorry-project'
        negative_project.mkdir()
        (negative_project / 'lakefile.toml').write_text('name = "flashforge-core-sorry-control"\nversion = "0.1.0"\n[[lean_lib]]\nname = "SorryControl"\n')
        (negative_project / 'lean-toolchain').write_text((HERE / 'lean-toolchain').read_text())
        sorry_source = negative_project / 'SorryControl.lean'
        sorry_source.write_text('import Std\ntheorem CoreDeliberateSorry : False := by sorry\n')
        sorry = run('sorry-control', [str(args.turbo_lean.resolve()), '--json', '--no-daemon', 'check', str(sorry_source),
                                      '--decl', 'CoreDeliberateSorry', '--project-dir', str(negative_project),
                                      '--kernel', 'standard', '--timeout', '180'])
        diagnostic = sorry.stdout + sorry.stderr
        require(sorry.returncode != 0 and 'Soundness hygiene violation' in diagnostic and 'sorry' in diagnostic.lower(),
                'TurboLean did not reject the deliberate sorry for the expected hygiene reason')
        result['deliberate_sorry_rejected'] = True
        result['sorry_control_rejected'] = True
        for filename, expected in result['proof_source_sha256'].items():
            original = Path(__file__) if filename == Path(__file__).name else HERE / filename
            require(digest(original) == expected, 'Contract or runner source changed during verification')
        result['status'] = 'passed'
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result['status'], result['error'] = 'failed', str(error)
    save()
    print(json.dumps({'status': result['status'], 'theorems': len(result['theorems']),
                      'native_comparisons': len(result['native_comparisons']), 'error': result.get('error')}, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
