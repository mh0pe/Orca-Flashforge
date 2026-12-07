#!/usr/bin/env python3
"""Exercise the original removed-assertion path with assertions enabled.

The positive translation unit is the unchanged production file. A separate
negative control restores only the old assertion and must abort at that exact
assertion. These different-configuration counters are kept separate from the
release coverage aggregation.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import re
import shlex
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
SOURCE = 'src/libslic3r/GCode/PressureEqualizer.cpp'
ANCHOR = '    // assert(m_gcode_lines[idx_cur_pos].extruding());'
RESTORED = '    assert(m_gcode_lines[idx_orig].extruding());'
CASE = 'pressure_gap_boundaries'


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def disable_core_dumps():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive-run', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--gcov', default='gcov-14')
    args = parser.parse_args()
    positive_dir, build = args.positive_run.resolve(), args.build_dir.resolve()
    positive_file = positive_dir / 'RESULT.json'
    positive = json.loads(positive_file.read_text())
    require(positive['status'] == 'passed' and positive['all_registered_cases_passed'], 'Fresh complete positive suite must pass')
    require(digest(positive_dir / 'core_tests') == positive['binary_sha256'], 'Positive binary changed')
    require(CASE in positive['registered_cases'], 'Positive fixture lacks the pressure gap cases')
    source = ROOT / SOURCE
    require(digest(source) == positive['source_sha256'][SOURCE], 'Original pressure source changed')
    subprocess.run(['git', 'diff', '--exit-code', positive['source_commit'], '--', 'src'], cwd=ROOT, check=True)
    require(not build.exists() or not any(build.iterdir()), 'Use a fresh empty evidence directory')
    build.mkdir(parents=True, exist_ok=True)
    result = {'schema_version': 1, 'status': 'running', 'source_commit': positive['source_commit'],
              'positive_result': str(positive_file), 'positive_result_sha256': digest(positive_file),
              'original_source_sha256': digest(source), 'production_source_modified': False,
              'configuration': 'Only original PressureEqualizer.cpp rebuilt with -UNDEBUG after recorded release flags',
              'release_coverage_creditable': False, 'whole_custom_scope_coverage_claimed': False, 'variants': []}
    env = dict(os.environ)
    env.update(positive['environment'])
    compile_base = next(row['command'] for row in positive['steps'] if row['name'] == 'compile')
    link_base = next(row['command'] for row in positive['steps'] if row['name'] == 'link')

    def save():
        (build / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')

    def run(record, name, command, timeout=600):
        path = build / record['name'] / (name + '.log')
        started = time.monotonic()
        with path.open('w') as stream:
            stream.write(shlex.join(command) + '\n')
            stream.flush()
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                       timeout=timeout, preexec_fn=disable_core_dumps)
        record['steps'].append({'name': name, 'command': command, 'exit_code': completed.returncode,
                                'seconds': round(time.monotonic() - started, 3), 'log': str(path), 'log_sha256': digest(path)})
        save()
        return completed.returncode, path

    try:
        for variant in ['original_assertions_enabled', 'restored_old_assertion']:
            directory = build / variant
            directory.mkdir()
            record = {'name': variant, 'steps': [], 'status': 'running'}
            result['variants'].append(record)
            target_source = source
            if variant == 'restored_old_assertion':
                text = source.read_text()
                require(text.count(ANCHOR) == 1, 'Removed assertion anchor changed')
                target_source = directory / source.name
                target_source.write_text(text.replace(ANCHOR, RESTORED))
            record['compiled_source'] = str(target_source)
            record['compiled_source_sha256'] = digest(target_source)
            obj, binary = directory / 'pressure.o', directory / 'pressure_tests'
            command = list(compile_base)
            command.remove('-fno-access-control')
            command[command.index('-c') + 1] = str(target_source)
            command[command.index('-o') + 1] = str(obj)
            command[1:1] = ['-I' + str(source.parent), '-I' + str(ROOT / 'src/libslic3r')]
            command.insert(command.index('-c'), '-UNDEBUG')
            env['GCOV_PREFIX'] = str(directory / ('original-profiles' if variant == 'original_assertions_enabled' else 'uncredited-profiles'))
            require(run(record, 'compile', command)[0] == 0, 'Pressure translation unit did not compile')
            record['object_sha256'] = digest(obj)
            command = list(link_base)
            command.insert(2, str(obj))
            command[command.index('-o') + 1] = str(binary)
            require(run(record, 'link', command)[0] == 0, 'Pressure alternate link failed')
            record['binary_sha256'], record['binary_bytes'] = digest(binary), binary.stat().st_size
            code, path = run(record, 'pressure-gap-case', [str(binary), '--case', CASE, str(directory / 'data')], timeout=60)
            text = path.read_text(errors='replace')
            if variant == 'original_assertions_enabled':
                reports = []
                for line in text.splitlines():
                    if line.startswith('{'):
                        try:
                            row = json.loads(line)
                            if row.get('case') == CASE:
                                reports.append(row)
                        except json.JSONDecodeError:
                            pass
                require(code == 0 and len(reports) == 1 and reports[0]['status'] == 'passed' and reports[0]['assertions'] == 7,
                        'Original assertion-enabled pressure behavior failed')
                record['report'] = reports[0]
                notes = obj.with_suffix('.gcno')
                data = Path(env['GCOV_PREFIX']) / str(obj.with_suffix('.gcda')).lstrip('/')
                require(notes.is_file() and data.is_file(), 'Original pressure counters were not produced')
                selected = directory / 'selected-profiles' / str(notes).lstrip('/')
                selected.parent.mkdir(parents=True, exist_ok=True)
                os.link(notes, selected)
                os.link(data, selected.with_suffix('.gcda'))
                record['profiles'] = {'notes': str(notes), 'notes_sha256': digest(notes), 'data': str(data), 'data_sha256': digest(data)}
                coverage = directory / 'coverage.json'
                coverage_command = [sys.executable, '-m', 'gcovr', '--root', str(ROOT), '--filter', re.escape(str(source)) + '$',
                                    '--gcov-executable', args.gcov, '--json-pretty', '--json', str(coverage), str(directory / 'selected-profiles')]
                require(run(record, 'coverage', coverage_command)[0] == 0, 'Assertion-enabled original coverage collection failed')
                record['coverage_report'], record['coverage_sha256'] = str(coverage), digest(coverage)
                record['status'] = 'passed'
            else:
                require(code == -signal.SIGABRT and 'Assertion' in text and 'm_gcode_lines[idx_orig].extruding()' in text and 'failed' in text,
                        'Restored assertion control did not fail at the intended assertion')
                record['status'] = 'detected'
                record['expected_signal'] = 'SIGABRT'
            binary.unlink()
            record['binary_retired_after_recording'] = True
            save()
        result['status'] = 'passed'
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result['status'], result['error'] = 'failed', str(error)
    save()
    print(json.dumps({'status': result['status'], 'error': result.get('error')}, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
