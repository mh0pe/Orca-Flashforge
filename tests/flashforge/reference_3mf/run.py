#!/usr/bin/env python3
"""Run immutable public 3MF references through the frozen original native core.

Only this fixture is compiled. Production objects are reused byte for byte from
the hash-verified core archive. Compiler counters are redirected to a fresh run.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import zipfile

import oracle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FROZEN = 'c45cc8216c184574c36873314ae7caea67c7a1ad'
OLD_ROOT = '/content/orca-coverage-0119b11a507b4650a06d84f0e5f947ca/Orca-Flashforge'
TARGETS = ['AppConfig.cpp', 'Config.cpp', 'Format/3mf.cpp', 'Format/bbs_3mf.cpp',
           'GCode.cpp', 'GCode/GCodeProcessor.cpp', 'GCode/PressureEqualizer.cpp',
           'Model.cpp', 'PlaceholderParser.cpp', 'Preset.cpp', 'PresetBundle.cpp',
           'PrintBase.cpp', 'PrintConfig.cpp', 'PrintObject.cpp', 'utils.cpp']
PROFILE = {'ndebug': True, 'orca_check_gcode_placeholders': 0,
           'tbb_max_allowed_parallelism': 1, 'tbb_task_arena_max_concurrency': 1}

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')

def require(value, message):
    if not value:
        raise RuntimeError(message)

def registrations(source_cases):
    rows = []
    for case in source_cases:
        modes = ['full']
        if case['category'] == '3mf-format':
            modes += ['legacy']
        if case['category'] == '3mf-project':
            modes += ['model-only', 'config-only']
        if case['id'] in ['3mf-consortium__box', 'project-examples__kuwait']:
            modes += ['cancel-' + str(stage) for stage in [1, 2, 3, 5, 6]]
        for mode in modes:
            rows.append({'name': case['id'] + '__' + mode, 'mode': mode, 'source': case})
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core-cache', type=Path, required=True)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--dependency-records', type=Path)
    parser.add_argument('--restoration-receipt', type=Path, required=True)
    parser.add_argument('--core-archive', type=Path, required=True)
    parser.add_argument('--binary-from', type=Path, help='Reuse only an exactly bound fixture from a prior attempt')
    parser.add_argument('--case', action='append', help='Explicit diagnostic subset; recorded as a bounded registry')
    args = parser.parse_args()
    cache, corpus, build = args.core_cache.resolve(), args.corpus.resolve(), args.build_dir.resolve()
    full = cache / 'Orca-Flashforge/build/colab-full-core'
    require(not build.exists() or not any(build.iterdir()), 'Use a fresh empty output directory')
    build.mkdir(parents=True, exist_ok=True)
    if os.name == 'posix':
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    result = {'schema_version': 1, 'source_commit': FROZEN, 'platform': sys.platform,
              'status': 'running', 'production_source_modified': False,
              'verification_complete': not bool(args.case),
              'source_implementations_replaced': False, 'whole_custom_scope_coverage_claimed': False,
              'execution_profile_required': PROFILE, 'steps': [], 'cases': [],
              'scope': ['src/libslic3r/' + target for target in TARGETS]}
    env = dict(os.environ, GCOV_PREFIX=str(build / 'profiles'), GCOV_PREFIX_STRIP='0',
               FLASHFORGE_CORE_RESOURCE_DIR=str(build / 'runtime-resources'))
    env['LD_LIBRARY_PATH'] = ':'.join(['/usr/lib/x86_64-linux-gnu', '/usr/lib', str(full / 'src/clipper2')])
    env['CPATH'] = '/usr/include/x86_64-linux-gnu'
    result['environment'] = {key: env[key] for key in ['GCOV_PREFIX', 'GCOV_PREFIX_STRIP',
                            'FLASHFORGE_CORE_RESOURCE_DIR', 'LD_LIBRARY_PATH', 'CPATH']}
    result['dependency_scope'] = 'Original Ubuntu core objects and actual runtime system dependencies; no other platform or dependency-version equivalence claimed'

    def run_step(name, command, cwd=ROOT, timeout=600, override_env=None):
        log = build / (name + '.log')
        start = time.monotonic()
        with log.open('w') as output:
            output.write(shlex.join([str(value) for value in command]) + '\n'); output.flush()
            process = subprocess.run(command, cwd=cwd, env=override_env or env,
                                     stdout=output, stderr=subprocess.STDOUT, timeout=timeout)
        result['steps'].append({'name': name, 'command': [str(value) for value in command],
                                'working_directory': str(cwd), 'exit_code': process.returncode,
                                'seconds': round(time.monotonic()-start, 3),
                                'log': str(log), 'log_sha256': digest(log)})
        write(build / 'RESULT.json', result)
        return process

    def relocate(value, source=False):
        value = str(value)
        value = value.replace(OLD_ROOT + '/build/colab-full-core', str(full))
        return value.replace(OLD_ROOT, str(ROOT) if source else str(cache / 'Orca-Flashforge'))

    try:
        require(subprocess.run(['git', 'diff', '--exit-code', FROZEN, '--', 'src'], cwd=ROOT).returncode == 0,
                'Production source differs from the frozen commit')
        require(not subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', 'src'], cwd=ROOT).strip(),
                'Untracked production files invalidate source admission')
        result['checkout_commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        fixture_files = [HERE / name for name in ['run.py', 'oracle.py', 'test_reference_3mf.cpp']]
        result['fixture_files_sha256'] = {str(p.relative_to(ROOT)): digest(p) for p in fixture_files}
        for path in fixture_files:
            shutil.copy2(path, build / path.name)
        result['runner_sha256'] = digest(HERE / 'run.py')
        manifest = corpus / 'manifest.json'
        tracked_manifest = ROOT / 'tests/flashforge/reference_corpus/manifest.json'
        if tracked_manifest.exists():
            require(digest(manifest) == digest(tracked_manifest), 'Corpus differs from the bound reference manifest')
            result['fixture_files_sha256'][str(tracked_manifest.relative_to(ROOT))] = digest(tracked_manifest)
        input_root = build / 'reference-inputs'; input_root.mkdir()
        shutil.copy2(manifest, input_root / 'manifest.json')
        expected = oracle.build(corpus)
        write(build / 'oracle.json', expected)
        for case in expected['cases']:
            target = input_root / case['input']; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(corpus / case['input'], target)
            require(digest(target) == case['sha256'], 'Retained corpus bytes changed')
        rows = registrations(expected['cases'])
        if args.case:
            require(len(args.case) == len(set(args.case)), 'Duplicate requested cases')
            require(set(args.case) <= {r['name'] for r in rows}, 'Unknown requested case')
            rows = [r for r in rows if r['name'] in args.case]
            result['explicit_case_subset'] = args.case
        write(build / 'registered-cases.json', rows)
        result['registered_cases'] = [row['name'] for row in rows]
        result['corpus_manifest_sha256'] = digest(manifest)
        for path in ['resources/info/nozzle_info.json', 'resources/info/filament_info.json']:
            target = build / 'runtime-resources' / path.removeprefix('resources/')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.check_output(['git', 'show', FROZEN + ':' + path], cwd=ROOT))
        if args.dependency_records:
            shutil.copytree(args.dependency_records, build / 'dependency-records')
        shutil.copy2(args.restoration_receipt, build / 'cache-restoration-receipt.json')
        shutil.copy2(cache / 'EVIDENCE_MANIFEST.json', build / 'original-cache-evidence-manifest.json')
        result['cache_restoration_receipt_sha256'] = digest(args.restoration_receipt)
        receipt = json.loads(args.restoration_receipt.read_text())
        original_evidence = json.loads((cache / 'EVIDENCE_MANIFEST.json').read_text())
        require(receipt['status'] == 'restored_verified' and receipt['production_source_commit'] == FROZEN,
                'Cache restoration receipt lacks verified original-source identity')
        require(digest(args.core_archive) == receipt['archive_sha256'] ==
                '03fe584f5d725e5f38ec9bd6c9ac4fff530011342ee1d994e4617b15c2297b4e',
                'Inherited core evidence archive differs from its admitted identity')
        with zipfile.ZipFile(args.core_archive) as original_zip:
            require(original_zip.read('EVIDENCE_MANIFEST.json') == (cache / 'EVIDENCE_MANIFEST.json').read_bytes(),
                    'Restored cache manifest differs from the admitted original archive')
        require(original_evidence['fork_commit'] == FROZEN, 'Inherited evidence source pin differs')
        result['inherited_core_evidence_archive_sha256'] = receipt['archive_sha256']
        result['verified_inherited_payloads_sha256'] = {}

        def verify_inherited(path):
            relative = str(Path(path).relative_to(cache))
            actual = digest(path)
            require(original_evidence['files'][relative]['sha256'] == actual,
                    'Inherited original evidence payload changed: ' + relative)
            result['verified_inherited_payloads_sha256'][relative] = actual
            return actual

        admission = cache / 'Orca-Flashforge/build/cache-recovery-001/environment-admission.json'
        verify_inherited(admission)
        shutil.copy2(admission, build / 'original-environment-admission.json')
        old_admission = json.loads(admission.read_text())
        tools = []
        for program in ['g++', 'gcov']:
            path = Path(shutil.which(program)).resolve()
            tools.append({'program': program, 'path': str(path), 'sha256': digest(path),
                          'version': subprocess.check_output([str(path), '--version'], text=True).splitlines()[0]})
            old_matches = [r for r in old_admission['compiler_tools'] if Path(r['path']).name == path.name]
            require(old_matches and old_matches[0]['sha256'] == digest(path), 'Compiler differs from admitted original core: ' + program)
        result['compiler_tools'] = tools
        archive = full / 'src/libslic3r/liblibslic3r.a'
        archive_manifest = full / 'archive-manifest.json'
        verify_inherited(archive_manifest); verify_inherited(archive)
        archived = json.loads(archive_manifest.read_text())
        require(digest(archive) == archived['thin_archive_sha256'], 'Original core archive bytes changed')
        for member in archived['members']:
            require(verify_inherited(Path(relocate(member['object']))) == member['sha256'], 'Original archive member changed: ' + member['object'])
        result['core_archive'] = {'path': str(archive), 'sha256': digest(archive),
                                  'verified_member_count': len(archived['members'])}
        shutil.copy2(archive_manifest, build / 'archive-manifest.json')
        link_record_path = full / 'probe-link-system-modules-0001.json'
        verify_inherited(link_record_path)
        link_record = json.loads(link_record_path.read_text())
        require(link_record['source_commit'] == FROZEN and link_record['status'] == 'passed'
                and not link_record['production_source_modified'], 'Cache lacks original-source passed-link identity')
        shutil.copy2(link_record_path, build / 'original-link-record.json')
        flags_path = full / 'src/libslic3r/CMakeFiles/libslic3r.dir/flags.make'
        verify_inherited(flags_path)
        shutil.copy2(flags_path, build / 'original-flags.make')
        flags = {}
        for line in flags_path.read_text().splitlines():
            if line.startswith(('CXX_DEFINES =', 'CXX_INCLUDES =', 'CXX_FLAGS =')):
                key, value = line.split(' = ', 1); flags[key] = shlex.split(value)
        require('-DNDEBUG' in flags['CXX_FLAGS'], 'Required release ABI flag absent')
        header = full / 'src/libslic3r/libslic3r_version.h'
        verify_inherited(header)
        require('#define ORCA_CHECK_GCODE_PLACEHOLDERS 0' in header.read_text(), 'Unexpected generated placeholder ABI')
        shutil.copy2(header, build / 'generated-libslic3r-version.h')
        obj, binary = build / 'reference_3mf_fixture.o', build / 'reference_3mf_tests'
        if args.binary_from:
            prior = args.binary_from.resolve(); prior_report = json.loads((prior / 'RESULT.json').read_text())
            require(prior_report['fixture_files_sha256'] == result['fixture_files_sha256'], 'Cannot reuse binary with different fixtures')
            require(digest(prior / binary.name) == prior_report['binary_sha256'], 'Reused binary changed')
            require(prior_report['compiler_tools'] == result['compiler_tools'], 'Reused fixture compiler identity differs')
            prior_artifacts = prior_report['artifact_sha256']
            require(digest(prior / obj.name) == prior_artifacts[obj.name], 'Reused fixture object changed')
            prior_note_hashes = {h for p, h in prior_artifacts.items() if Path(p).name == obj.with_suffix('.gcno').name}
            require(len(prior_note_hashes) == 1 and digest(prior / obj.with_suffix('.gcno').name) in prior_note_hashes,
                    'Reused fixture compiler notes changed or lack unique prior binding')
            for path in [prior / binary.name, prior / obj.name, prior / obj.with_suffix('.gcno').name]:
                shutil.copy2(path, build / path.name)
            shutil.copy2(prior / 'RESULT.json', build / 'reused-fixture-original-result.json')
            result['reused_fixture_result_sha256'] = digest(prior / 'RESULT.json')
            result['linked_inputs_sha256'] = prior_report['linked_inputs_sha256']
            result['fixture_binary_reused_from'] = str(prior)
        else:
            options = [relocate(x, source=True) for key in ['CXX_DEFINES', 'CXX_INCLUDES', 'CXX_FLAGS'] for x in flags[key]]
            require(run_step('compile', ['g++', *options, '-c', str(HERE / 'test_reference_3mf.cpp'), '-o', str(obj)]).returncode == 0,
                    'New fixture compilation failed')
            command, skip = [], False
            for value in link_record['command']:
                if skip:
                    skip = False; continue
                if value == '-o':
                    skip = True; continue
                if value.startswith(('-Wl,--dependency-file=', 'CMakeFiles/libslic3r_tests.dir/')):
                    continue
                if value.endswith(('.a', '.so', '.o')) or '.so.' in value:
                    if not Path(value).is_absolute():
                        value = os.path.normpath(str(Path(link_record['working_directory']) / value))
                command.append(relocate(value))
            command[0] = 'g++'; command[1:1] = [str(obj)]; command += ['-o', str(binary)]
            result['linked_inputs_sha256'] = {value: digest(value) for value in command[1:] if Path(value).is_file()}
            for value in result['linked_inputs_sha256']:
                if Path(value).is_relative_to(cache): verify_inherited(Path(value))
            require(run_step('link', command).returncode == 0, 'New fixture link failed')
        result['binary'] = str(binary); result['binary_sha256'] = digest(binary)
        ldd = subprocess.run(['ldd', str(binary)], env=env, capture_output=True, text=True, check=True)
        (build / 'dynamic-libraries.txt').write_text(ldd.stdout)
        result['loaded_dependency_sha256'] = {}
        for line in ldd.stdout.splitlines():
            tokens = line.strip().split()
            paths = [Path(token) for token in tokens if token.startswith('/')]
            for path in paths:
                if path.is_file(): result['loaded_dependency_sha256'][str(path.resolve())] = digest(path)
        for index, row in enumerate(rows):
            expectation = build / 'case-oracles' / (row['name'] + '.json')
            expectation.parent.mkdir(exist_ok=True); write(expectation, row['source'])
            step = 'case-%03d-%s' % (index, row['name'])
            completed = run_step(step, [str(binary), row['name'], row['mode'], str(input_root / row['source']['input']),
                                        str(expectation), str(build / 'data' / row['name'])], timeout=120)
            reports = []
            for line in (build / (step + '.log')).read_text(errors='replace').splitlines():
                if line.startswith('{'):
                    try:
                        value = json.loads(line)
                        if value.get('case') == row['name']: reports.append(value)
                    except json.JSONDecodeError: pass
            report = reports[0] if len(reports) == 1 else None
            profile_valid = bool(report) and all(report.get(k) == PROFILE for k in ['execution_profile_before', 'execution_profile'])
            passed = completed.returncode == 0 and profile_valid and report.get('status') == 'passed' and report.get('assertions', 0) > 0
            result['cases'].append({'name': row['name'], 'mode': row['mode'], 'source_id': row['source']['id'],
                                    'exit_code': completed.returncode, 'status': 'passed' if passed else 'failed',
                                    'execution_profile_validated': profile_valid, 'report': report})
            write(build / 'RESULT.json', result)
            print(row['name'], result['cases'][-1]['status'], flush=True)
        result['assertions'] = sum(case['report']['assertions'] for case in result['cases'] if case['report'])
        result['all_registered_cases_passed'] = bool(rows) and all(case['status'] == 'passed' for case in result['cases'])
        result['profiles'] = []; result['source_sha256'] = {}; result['raw_coverage_artifacts_sha256'] = {}
        notes = [(full / 'src/libslic3r/CMakeFiles/libslic3r.dir' / (name + '.gcno'),
                  Path(OLD_ROOT) / 'build/colab-full-core/src/libslic3r/CMakeFiles/libslic3r.dir' / (name + '.gcda')) for name in TARGETS]
        fixture_counter_root = args.binary_from.resolve() if args.binary_from else build
        notes.append((obj.with_suffix('.gcno'), fixture_counter_root / obj.with_suffix('.gcda').name))
        for index, (note, original_counter) in enumerate(notes):
            require(note.exists(), 'Original compiler notes absent: ' + str(note))
            if note.is_relative_to(cache): verify_inherited(note)
            data = build / 'profiles' / str(original_counter).lstrip('/')
            if not data.exists():
                result['profiles'].append({'original_notes': str(note), 'counter_file_emitted': False}); continue
            selected = build / 'selected-profiles' / note.name
            selected.parent.mkdir(exist_ok=True)
            require(not selected.exists(), 'Duplicate profile basename')
            shutil.copy2(note, selected); shutil.copy2(data, selected.with_suffix('.gcda'))
            raw_dir = build / 'raw-gcov' / ('tu-%03d' % index); raw_dir.mkdir(parents=True)
            require(run_step('gcov-%03d' % index, ['gcov', '--branch-probabilities', '--branch-counts', '--json-format', str(selected)], cwd=raw_dir).returncode == 0,
                    'Original raw GCC export failed')
            raw_paths = list(raw_dir.glob('*.gcov.json.gz')); require(len(raw_paths) == 1, 'Expected one original GCC JSON artifact')
            raw = raw_paths[0]
            with gzip.open(raw, 'rt') as stream: decoded = json.load(stream)
            require(decoded.get('gcc_version') == '13.3.0' and decoded.get('format_version') == '1', 'Unexpected original compiler coverage cohort')
            for source in decoded['files']:
                for line in source['lines']:
                    require(type(line['count']) is int and line['count'] >= 0, 'Invalid raw line counter')
                    for branch in line.get('branches', []):
                        require(type(branch['count']) is int and branch['count'] >= 0, 'Invalid raw branch counter')
                for function in source.get('functions', []):
                    require(type(function['execution_count']) is int and function['execution_count'] >= 0, 'Invalid raw function counter')
                original = source['file']
                relative = None
                for prefix in [OLD_ROOT + '/', str(ROOT) + '/']:
                    if original.startswith(prefix): relative = original[len(prefix):]; break
                if relative: relative = os.path.normpath(relative)
                if relative and relative.startswith('src/') and (ROOT / relative).is_file():
                    current = digest(ROOT / relative)
                    frozen_bytes = subprocess.check_output(['git', 'show', FROZEN + ':' + relative], cwd=ROOT)
                    require(hashlib.sha256(frozen_bytes).hexdigest() == current, 'Credited source is not the frozen Git blob')
                    result['source_sha256'][relative] = current
            result['profiles'].append({'original_notes': str(note), 'original_counter_path': str(original_counter),
                                        'notes': str(selected), 'notes_sha256': digest(selected),
                                        'data': str(selected.with_suffix('.gcda')), 'data_sha256': digest(selected.with_suffix('.gcda')),
                                        'counter_file_emitted': True})
            result['raw_coverage_artifacts_sha256'][str(raw.relative_to(build))] = digest(raw)
        result['coverage_collection'] = {'status': 'passed', 'raw_original_gcc_reports': len(result['raw_coverage_artifacts_sha256']),
                                         'compiler_counters_modified': False}
        for relative, expected_hash in result['fixture_files_sha256'].items():
            require(digest(ROOT / relative) == expected_hash, 'Fixture changed during execution')
        require(subprocess.run(['git', 'diff', '--exit-code', FROZEN, '--', 'src'], cwd=ROOT).returncode == 0,
                'Production source changed during execution')
        result['status'] = 'passed' if result['all_registered_cases_passed'] else 'failed'
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result['status'] = 'failed'; result['error'] = str(error)
    # Keep selected notes and data exactly once so raw object identity is unique.
    selected_files = [p for p in build.rglob('*') if p.is_file() and 'profiles' not in p.relative_to(build).parts
                      and p.name != 'RESULT.json'
                      and (p.suffix not in ['.gcno', '.gcda'] or p.relative_to(build).parts[0] == 'selected-profiles')]
    result['artifact_sha256'] = {str(p.relative_to(build)): digest(p) for p in sorted(selected_files)}
    write(build / 'RESULT.json', result)
    print(json.dumps({'status': result['status'], 'cases': len(result['cases']), 'assertions': result.get('assertions'),
                      'error': result.get('error')}), flush=True)
    return 0 if result['status'] == 'passed' else 1

if __name__ == '__main__':
    raise SystemExit(main())
