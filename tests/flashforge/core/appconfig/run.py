#!/usr/bin/env python3
"""Execute a bounded AppConfig suite with unchanged original compiled core objects."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FROZEN = 'c45cc8216c184574c36873314ae7caea67c7a1ad'
OBJECT_SOURCES = ['AppConfig.cpp', 'Config.cpp', 'LocalesUtils.cpp', 'Platform.cpp',
                  'Semver.cpp', 'Thread.cpp', 'libslic3r.cpp', 'utils.cpp']
COVERAGE_SOURCES = ['AppConfig.cpp', 'Config.cpp', 'utils.cpp']
HEADERS = ['AppConfig.hpp', 'Config.hpp', 'Utils.hpp', 'Thread.hpp', 'LocalesUtils.hpp',
           'Platform.hpp', 'Semver.hpp', 'libslic3r.h']


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core-build-dir', type=Path, default=ROOT / 'build/full-coverage')
    parser.add_argument('--deps-prefix', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--cxx')
    parser.add_argument('--gcov', default='gcov-14')
    parser.add_argument('--coverage', choices=['gcov'], default='gcov')
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    full, deps, build = args.core_build_dir.resolve(), args.deps_prefix.resolve(), args.build_dir.resolve()
    require(not build.exists() or not any(build.iterdir()), 'Use a fresh empty evidence directory')
    build.mkdir(parents=True, exist_ok=True)
    fixture = HERE / 'test_appconfig.cpp'
    shutil.copy2(fixture, build / 'fixture-source.cpp')
    shutil.copy2(Path(__file__), build / 'runner-source.py')
    shutil.copy2(HERE / 'DERIVATION.json', build / 'fixture-derivation.json')
    fixture_hash = digest(fixture)
    env = dict(os.environ)
    env.update(CPATH=str(deps / 'usr/include/x86_64-linux-gnu'),
               LD_LIBRARY_PATH=':'.join(str(deps / part) for part in ['usr/lib/x86_64-linux-gnu', 'usr/lib']),
               GCOV_PREFIX=str(build / 'profiles'), GCOV_PREFIX_STRIP='0',
               FLASHFORGE_CORE_RESOURCE_DIR=str(build / 'runtime-resources'))
    result = {'schema_version': 1, 'status': 'running', 'source_commit': FROZEN, 'platform': sys.platform,
              'suite': 'bounded-original-AppConfig', 'production_source_modified': False,
              'source_implementations_replaced': False, 'full_core_suite_passed': False,
              'whole_custom_scope_coverage_claimed': False, 'steps': [], 'cases': [],
              'private_access': '-fno-access-control applies only to the fixture, including explicit malformed internal-state injection.',
              'environment': {key: env[key] for key in ['CPATH', 'LD_LIBRARY_PATH', 'GCOV_PREFIX', 'GCOV_PREFIX_STRIP', 'FLASHFORGE_CORE_RESOURCE_DIR']},
              'scope': ['src/libslic3r/' + source for source in COVERAGE_SOURCES],
              'dependency_scope': 'Actual original utility objects and their real Boost, TBB, OpenSSL and semver dependencies. The incomplete slicing archive and its GCode behavior are not part of this run.'}

    def save():
        (build / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n')

    def run(name, command, cwd=ROOT, timeout=600):
        log = build / (name + '.log')
        started = time.monotonic()
        with log.open('w') as stream:
            stream.write(shlex.join(command) + '\n')
            stream.flush()
            completed = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
        result['steps'].append({'name': name, 'command': command, 'working_directory': str(cwd),
                                'exit_code': completed.returncode, 'seconds': round(time.monotonic() - started, 3),
                                'log': str(log), 'log_sha256': digest(log)})
        save()
        return completed

    try:
        subprocess.run(['git', 'diff', '--exit-code', FROZEN, '--', 'src', 'cmake', 'CMakeLists.txt', 'version.inc'], cwd=ROOT, check=True)
        require(not subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', 'src'], cwd=ROOT).strip(),
                'Untracked production files invalidate the frozen baseline')
        result['source_sha256'] = {'src/libslic3r/' + name: digest(ROOT / 'src/libslic3r' / name)
                                   for name in OBJECT_SOURCES + HEADERS}
        for name in ['nozzle_info.json', 'filament_info.json']:
            original = 'resources/info/' + name
            target = build / 'runtime-resources/info' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.check_output(['git', 'show', FROZEN + ':' + original], cwd=ROOT))
        object_dir = full / 'src/libslic3r/CMakeFiles/libslic3r.dir'
        objects = [object_dir / (name + '.o') for name in OBJECT_SOURCES]
        for path in objects:
            require(path.is_file() and path.with_suffix('.gcno').is_file(), 'Missing original dependency object/notes: ' + str(path))
        result['original_objects'] = [{'source': 'src/libslic3r/' + name, 'object': str(path), 'sha256': digest(path),
                                       'notes_sha256': digest(path.with_suffix('.gcno'))}
                                      for name, path in zip(OBJECT_SOURCES, objects)]
        flags_path = object_dir / 'flags.make'
        flags = {}
        for line in flags_path.read_text().splitlines():
            if line.startswith(('CXX_DEFINES =', 'CXX_INCLUDES =', 'CXX_FLAGS =')):
                key, value = line.split(' = ', 1)
                flags[key] = shlex.split(value)
        generated_link = full / 'tests/libslic3r/CMakeFiles/libslic3r_tests.dir/link.txt'
        inherited_link = shlex.split(generated_link.read_text())
        compiler = args.cxx or inherited_link[0]
        obj, binary = build / 'test_appconfig.o', build / 'appconfig_tests'
        fixture_options = [arg for arg in flags['CXX_FLAGS'] if not arg.startswith(('--param=ggc-min-expand=', '--param=ggc-min-heapsize='))]
        fixture_options += ['--param=ggc-min-expand=2', '--param=ggc-min-heapsize=8192']
        command = [compiler, *flags['CXX_DEFINES'], *flags['CXX_INCLUDES'], *fixture_options,
                   '-fno-access-control', '-c', str(fixture), '-o', str(obj)]
        result['generated_flags_sha256'] = digest(flags_path)
        require(run('compile', command).returncode == 0, 'Bounded fixture compilation failed')
        libraries = []
        for argument in inherited_link:
            path = Path(argument)
            if path.is_absolute() and ('libboost_' in path.name or path.name.startswith(('libtbb.so', 'libtbbmalloc.so'))):
                require(path.is_file(), 'Missing actual dependency: ' + argument)
                if path not in libraries:
                    libraries.append(path)
        cache = {}
        for line in (full / 'CMakeCache.txt').read_text().splitlines():
            if line.startswith('OPENSSL_CRYPTO_LIBRARY:'):
                cache['crypto'] = Path(line.split('=', 1)[1])
        require(cache.get('crypto', Path('/nonexistent')).is_file(), 'Original configured OpenSSL crypto library is unavailable')
        libraries += [cache['crypto']]
        archives = [full / 'src/boost/libnowide.a', full / 'src/semver/libsemver.a']
        require(all(path.is_file() for path in archives), 'Missing original utility archive')
        result['link_dependency_sha256'] = {str(path): digest(path) for path in archives + libraries}
        command = [compiler, '--coverage', str(obj), *map(str, objects), *map(str, archives), *map(str, libraries),
                   '-pthread', '-ldl', '-lrt', '-o', str(binary)]
        for directory in [deps / 'usr/lib/x86_64-linux-gnu', deps / 'usr/lib']:
            command += ['-Wl,-rpath,' + str(directory), '-Wl,-rpath-link,' + str(directory)]
        require(run('link', command).returncode == 0, 'Bounded original-object link failed')
        result.update(binary=str(binary), binary_sha256=digest(binary))
        discovery = subprocess.run([str(binary), '--list'], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
        require(discovery.returncode == 0, 'Case discovery failed: ' + discovery.stderr)
        registrations = [json.loads(line) for line in discovery.stdout.splitlines() if line.startswith('{"registered_cases":')]
        require(len(registrations) == 1, 'Expected one real registration census')
        registered = registrations[0]['registered_cases']
        expected = json.loads((HERE / 'DERIVATION.json').read_text())['cases']
        require(len(registered) == 11 and len(set(registered)) == 11 and set(registered) == set(expected), 'Bounded case census differs')
        result['registered_cases'] = registered
        for index, name in enumerate(registered):
            step = f'case-{index:03d}-{name}'
            completed = run(step, [str(binary), '--case', name, str(build / 'data')], timeout=90)
            reports = []
            for line in (build / (step + '.log')).read_text(errors='replace').splitlines():
                if line.startswith('{'):
                    try:
                        row = json.loads(line)
                        if row.get('case') == name:
                            reports.append(row)
                    except json.JSONDecodeError:
                        pass
            valid = len(reports) == 1 and reports[0].get('status') == 'passed' and reports[0].get('assertions', 0) > 0
            result['cases'].append({'name': name, 'exit_code': completed.returncode,
                                     'status': 'passed' if completed.returncode == 0 and valid else 'failed',
                                     'report': reports[0] if len(reports) == 1 else None})
            save()
            print(name, result['cases'][-1]['status'], flush=True)
        profiles = []
        for note in [object_dir / (name + '.gcno') for name in COVERAGE_SOURCES] + [obj.with_suffix('.gcno')]:
            data = build / 'profiles' / str(note.with_suffix('.gcda')).lstrip('/')
            selected = build / 'selected-profiles' / str(note).lstrip('/')
            selected.parent.mkdir(parents=True, exist_ok=True)
            os.link(note, selected)
            if data.exists():
                os.link(data, selected.with_suffix('.gcda'))
            profiles.append({'notes': str(selected), 'notes_sha256': digest(selected),
                             'data': str(data) if data.exists() else None, 'data_sha256': digest(data) if data.exists() else None})
        result['profiles'] = profiles
        target_filter = re.escape(str(ROOT / 'src/libslic3r')) + '/(?:' + '|'.join(re.escape(path) for path in COVERAGE_SOURCES + HEADERS) + ')$'
        command = [sys.executable, '-m', 'gcovr', '--root', str(ROOT), '--filter', target_filter,
                   '--gcov-executable', args.gcov, '--json-pretty', '--json', str(build / 'coverage.json'), str(build / 'selected-profiles')]
        require(run('coverage', command).returncode == 0, 'Bounded coverage collection failed')
        for index, profile in enumerate(profiles):
            directory = build / 'raw-gcov' / f'tu-{index:03d}'
            directory.mkdir(parents=True)
            command = [*shlex.split(args.gcov), '--branch-probabilities', '--branch-counts', '--json-format', profile['notes']]
            require(run(f'raw-gcov-{index:03d}', command, cwd=directory).returncode == 0, 'Raw compiler coverage export failed')
            require(bool(list(directory.glob('*.gcov.json.gz'))), 'GCC did not emit raw JSON')
        require(digest(fixture) == fixture_hash, 'Bounded fixture changed during execution')
        result.update(fixture_source_sha256=fixture_hash, runner_sha256=digest(build / 'runner-source.py'))
        result['fixture_files_sha256'] = {'tests/flashforge/core/appconfig/test_appconfig.cpp': fixture_hash,
                                          'tests/flashforge/core/appconfig/run.py': result['runner_sha256'],
                                          'tests/flashforge/core/appconfig/DERIVATION.json': digest(build / 'fixture-derivation.json')}
        selected = [path for path in (build / 'selected-profiles').rglob('*') if path.is_file()]
        selected += list((build / 'raw-gcov').rglob('*.gcov.json.gz'))
        selected += [path for path in (build / 'data').rglob('*') if path.is_file()]
        selected += [binary, build / 'coverage.json', build / 'fixture-source.cpp', build / 'runner-source.py', build / 'fixture-derivation.json']
        result['artifact_sha256'] = {str(path.relative_to(build)): digest(path) for path in selected}
        result['assertions'] = sum(row['report']['assertions'] for row in result['cases'] if row['report'])
        result['all_registered_cases_passed'] = len(result['cases']) == 11 and all(row['status'] == 'passed' for row in result['cases'])
        for row in result['original_objects']:
            require(digest(row['object']) == row['sha256'], 'An original linked object changed during execution')
        subprocess.run(['git', 'diff', '--exit-code', FROZEN, '--', 'src'], cwd=ROOT, check=True)
        result['status'] = 'passed' if result['all_registered_cases_passed'] else 'failed'
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result['status'], result['error'] = 'failed', str(error)
    save()
    print(json.dumps({key: result[key] for key in ['status', 'all_registered_cases_passed', 'assertions', 'error'] if key in result}, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
