#!/usr/bin/env python3
"""Reconstructed frozen-source build probe; every invocation creates fresh evidence."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
FROZEN = 'c45cc8216c184574c36873314ae7caea67c7a1ad'
GUARDED = ['src', 'cmake', 'CMakeLists.txt', 'version.inc']
OCCT_REPLACED = ['TKXDESTEP', 'TKSTEP', 'TKSTEP209', 'TKSTEPAttr', 'TKSTEPBase']


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_cache(build):
    values = {}
    for line in (build / 'CMakeCache.txt').read_text().splitlines():
        if not line.startswith(('//', '#')) and '=' in line and ':' in line.split('=', 1)[0]:
            key, value = line.split('=', 1)
            values[key.split(':', 1)[0]] = value
    return values


def original_command(build):
    directory = build / 'tests/libslic3r'
    command_file = directory / 'CMakeFiles/libslic3r_tests.dir/link.txt'
    lines = [line for line in command_file.read_text().splitlines() if line.strip()]
    require(len(lines) == 1, 'Expected one generated original linker invocation')
    return shlex.split(lines[0]), directory


def find_library(prefix, name):
    for directory in [prefix / 'usr/lib/x86_64-linux-gnu', prefix / 'usr/lib']:
        path = directory / ('lib' + name + '.so')
        if path.exists():
            return path
    raise RuntimeError('Missing actual dependency: lib' + name + '.so')


def available_link_library(command, cwd, library_dirs, env, name):
    """Resolve an actual linkable file using the recorded link search paths."""
    directories = []
    for index, argument in enumerate(command):
        if argument == '-L' and index + 1 < len(command):
            directories.append(Path(command[index + 1]))
        elif argument.startswith('-L') and len(argument) > 2:
            directories.append(Path(argument[2:]))
    directories.extend(library_dirs)
    directories = [directory if directory.is_absolute() else cwd / directory for directory in directories]
    for directory in directories:
        for extension in ['.so', '.a']:
            path = directory / ('lib' + name + extension)
            if path.is_file():
                return path.resolve()
    for extension in ['.so', '.a']:
        filename = 'lib' + name + extension
        query = [command[0], *['-L' + str(directory) for directory in directories], '-print-file-name=' + filename]
        answer = subprocess.check_output(query, cwd=cwd, env=env, text=True).strip()
        path = Path(answer)
        if answer != filename and path.is_file():
            return path.resolve()
    return None


def append_headless_support(command, build, result):
    support = build / 'headless-nanosvg.o'
    require(support.is_file(), 'Run build-link-support first')
    records = [json.loads(path.read_text()) for path in sorted(build.glob('probe-build-link-support-*.json'))]
    require(any(row.get('status') == 'passed' and row.get('exit_code') == 0 and row.get('source_commit') == FROZEN and
                row.get('support_object', {}).get('sha256') == digest(support) for row in records),
            'Support object must match successful original-header compilation')
    crypto = Path(read_cache(build)['OPENSSL_CRYPTO_LIBRARY'])
    require(crypto.is_file(), 'Missing actual OpenSSL crypto library')
    command += [str(support), str(crypto)]
    result['headless_link_support'] = {'original_nanosvg_object': str(support), 'sha256': digest(support),
                                       'openssl_crypto': str(crypto), 'openssl_crypto_sha256': digest(crypto)}


def archive_manifest(build):
    archive = build / 'src/libslic3r/liblibslic3r.a'
    if not archive.is_file():
        return None
    members = []
    with archive.open('rb') as stream:
        thin = stream.read(8) == b'!<thin>\n'
    if not thin:
        return {'path': str(archive), 'sha256': digest(archive), 'thin': False}
    output = subprocess.check_output(['ar', 't', str(archive)], cwd=ROOT, text=True)
    for name in output.splitlines():
        member = Path(name)
        if not member.is_absolute():
            member = (archive.parent / member).resolve()
        require(member.is_file(), 'Thin archive member missing: ' + str(member))
        members.append({'object': str(member), 'sha256': digest(member)})
    require(members, 'Archive has no members')
    record = {'source_commit': FROZEN, 'production_source_modified': False,
              'mode': 'created-thin-by-cmake', 'thin_archive_sha256': digest(archive),
              'member_count': len(members), 'members': members}
    path = build / 'archive-manifest.json'
    path.write_text(json.dumps(record, indent=2) + '\n')
    return {'path': str(archive), 'sha256': digest(archive), 'thin': True,
            'manifest': str(path), 'manifest_sha256': digest(path), 'members': len(members)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['configure', 'build', 'compile-one', 'link-original', 'build-link-support', 'link-system-modules', 'run-tests'])
    parser.add_argument('--build-dir', type=Path, default=ROOT / 'build/full-coverage')
    parser.add_argument('--deps-prefix', type=Path, required=True)
    parser.add_argument('--cmake', default='cmake')
    parser.add_argument('--cgal-dir', type=Path)
    parser.add_argument('--cxx', default=shutil.which('g++-14') or 'g++')
    parser.add_argument('--cc', default=shutil.which('gcc-14') or 'gcc')
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--timeout', type=int, default=21600)
    parser.add_argument('--headless-support', action='store_true')
    parser.add_argument('--failed-build-log', type=Path)
    parser.add_argument('--reporter', default='console')
    parser.add_argument('--gcc-low-memory', action='store_true', help='Use more frequent GCC garbage collection without changing generated-code semantics')
    parser.add_argument('--source', type=Path, help='Original source to retry with the generated compiler invocation')
    parser.add_argument('--gcc-gc-min-expand', type=int, default=2)
    parser.add_argument('--gcc-gc-min-heapsize', type=int, default=8192)
    args = parser.parse_args()
    if os.name == 'posix':
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    require(args.jobs > 0 and args.timeout > 0, 'Jobs and timeout must be positive')
    build, deps = args.build_dir.resolve(), args.deps_prefix.resolve()
    require((deps / 'usr/include').exists(), 'Dependency prefix must contain usr/include')
    subprocess.run(['git', 'diff', '--exit-code', FROZEN, '--', *GUARDED], cwd=ROOT, check=True)
    require(not subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', *GUARDED], cwd=ROOT).strip(),
            'Untracked files in guarded production/build source paths')
    build.mkdir(parents=True, exist_ok=True)
    existing = [path for path in build.glob('probe-' + args.phase + '-*.json')
                if re.fullmatch(r'probe-' + re.escape(args.phase) + r'-\d+\.json', path.name)]
    number = max([int(path.stem.rsplit('-', 1)[1]) for path in existing] + [0]) + 1
    stem = f'probe-{args.phase}-{number:04d}'
    result_path, log = build / (stem + '.json'), build / (stem + '.log')
    runner_snapshot = build / (stem + '-runner.py')
    shutil.copy2(Path(__file__), runner_snapshot)
    env = dict(os.environ)
    dirs = [deps / 'usr/lib/x86_64-linux-gnu', deps / 'usr/lib', build / 'src/clipper2']
    env.update(CPATH=str(deps / 'usr/include/x86_64-linux-gnu'),
               LD_LIBRARY_PATH=':'.join(map(str, dirs)), LIBRARY_PATH=':'.join(map(str, dirs[:2])),
               PKG_CONFIG_SYSROOT_DIR=str(deps),
               PKG_CONFIG_LIBDIR=':'.join(str(deps / p) for p in ['usr/lib/x86_64-linux-gnu/pkgconfig', 'usr/lib/pkgconfig', 'usr/share/pkgconfig']),
               GCOV_PREFIX=str(build / 'inherited-uncredited-profiles'), GCOV_PREFIX_STRIP='0')
    test_diff = subprocess.check_output(['git', 'diff', FROZEN, '--', 'tests/libslic3r'], cwd=ROOT)
    result = {'schema_version': 1, 'phase': args.phase, 'source_commit': FROZEN,
              'checkout_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'production_source_modified': False, 'production_cmake_modified': False,
              'test_compatibility_diff_sha256': hashlib.sha256(test_diff).hexdigest(),
              'runner_sha256': digest(runner_snapshot), 'runner_snapshot': str(runner_snapshot), 'status': 'running', 'exit_code': None,
              'environment': {key: env[key] for key in ['CPATH', 'LD_LIBRARY_PATH', 'LIBRARY_PATH', 'PKG_CONFIG_SYSROOT_DIR', 'PKG_CONFIG_LIBDIR', 'GCOV_PREFIX', 'GCOV_PREFIX_STRIP']},
              'dependency_scope': 'Real libraries resolved in this environment. Original modules are preserved when available; only recorded missing modules are adapted. This Linux GCC core build does not establish pinned-dependency equivalence or GUI/other-platform behavior.',
              'headless_link_support': False, 'whole_custom_scope_coverage_claimed': False}
    (build / (stem + '-test-compatibility.patch')).write_bytes(test_diff)
    command, cwd = [], ROOT
    try:
        if args.phase == 'configure':
            require(args.cgal_dir is not None and args.cgal_dir.exists(), 'Supply the exact CGAL 5.4 CMake package directory')
            prefix = deps / 'usr'
            options = {'CMAKE_BUILD_TYPE': 'Release', 'SLIC3R_GUI': 'OFF', 'SLIC3R_BUILD_TESTS': 'ON',
                       'SLIC3R_STATIC': 'OFF', 'SLIC3R_PCH': 'OFF', 'CMAKE_EXPORT_COMPILE_COMMANDS': 'ON',
                       'CMAKE_CXX_COMPILER': args.cxx, 'CMAKE_C_COMPILER': args.cc,
                       'CMAKE_C_FLAGS': '--coverage -O0 -g0', 'CMAKE_CXX_FLAGS': '--coverage -O0 -g0',
                       'CMAKE_C_FLAGS_RELEASE': '-O0 -DNDEBUG', 'CMAKE_CXX_FLAGS_RELEASE': '-O0 -DNDEBUG',
                       'CMAKE_EXE_LINKER_FLAGS': '--coverage', 'CMAKE_SHARED_LINKER_FLAGS': '--coverage',
                       'CMAKE_PREFIX_PATH': str(prefix), 'CGAL_DIR': str(args.cgal_dir.resolve()),
                       'DBUS_LIBRARIES': str(find_library(deps, 'dbus-1')),
                       'DBUS_INCLUDE_DIR': str(prefix / 'include/dbus-1.0'),
                       'DBUS_ARCH_INCLUDE_DIR': str(prefix / 'lib/x86_64-linux-gnu/dbus-1.0/include'),
                       'LIBNOISE_INCLUDE_DIR': str(prefix / 'include'), 'LIBNOISE_LIBRARY': str(find_library(deps, 'noise')),
                       'OPENVDB_FIND_MODULE_PATH': str(prefix / 'lib/x86_64-linux-gnu/cmake/OpenVDB')}
            for language in ['C', 'CXX']:
                options[f'CMAKE_{language}_ARCHIVE_CREATE'] = '<CMAKE_AR> qcT <TARGET> <LINK_FLAGS> <OBJECTS>'
                options[f'CMAKE_{language}_ARCHIVE_APPEND'] = '<CMAKE_AR> qT <TARGET> <LINK_FLAGS> <OBJECTS>'
            if args.gcc_low_memory:
                options['CMAKE_CXX_FLAGS'] += ' --param=ggc-min-expand=10 --param=ggc-min-heapsize=32768'
            command = [args.cmake, '-S', str(ROOT), '-B', str(build), '-G', 'Unix Makefiles']
            command += ['-D' + key + '=' + value for key, value in options.items()]
        elif args.phase == 'build':
            command = [args.cmake, '--build', str(build), '--target', 'libslic3r_tests', '--parallel', str(args.jobs)]
        elif args.phase == 'compile-one':
            require(args.source is not None, 'Supply an original source path for the targeted retry')
            source = args.source.resolve()
            require(source.is_file() and source.is_relative_to(ROOT / 'src'), 'Retry source must be in guarded production sources')
            require(0 <= args.gcc_gc_min_expand <= 100 and args.gcc_gc_min_heapsize >= 4096, 'Invalid GCC collection parameters')
            entries = json.loads((build / 'compile_commands.json').read_text())
            entries = [entry for entry in entries if Path(entry['file']).resolve() == source]
            require(len(entries) == 1, 'Expected exactly one original generated compiler command')
            entry = entries[0]
            original = entry.get('arguments') or shlex.split(entry['command'])
            cwd = Path(entry['directory'])
            output_argument = original[original.index('-o') + 1]
            output = (cwd / output_argument).resolve()
            require(not output.exists(), 'Targeted retry must not overwrite a completed object')
            require(source == Path(original[original.index('-c') + 1]).resolve(), 'Generated command source mismatch')
            command = [arg for arg in original if not arg.startswith(('--param=ggc-min-expand=', '--param=ggc-min-heapsize='))]
            command += ['--param=ggc-min-expand=' + str(args.gcc_gc_min_expand),
                        '--param=ggc-min-heapsize=' + str(args.gcc_gc_min_heapsize),
                        '-MD', '-MT', output_argument, '-MF', output_argument + '.d']
            preserved = []
            prior_directory = build / (stem + '-prior-incomplete-artifacts')
            for prior in [output.with_suffix('.gcno'), Path(str(output) + '.d')]:
                if prior.exists():
                    prior_directory.mkdir(exist_ok=True)
                    archived = prior_directory / prior.name
                    preserved.append({'original_path': str(prior), 'preserved_path': str(archived),
                                      'sha256': digest(prior), 'bytes': prior.stat().st_size})
                    prior.rename(archived)
            result['original_generated_command'] = original
            result['retry_source'] = {'path': str(source), 'sha256': digest(source)}
            result['compiler_gc_parameters'] = {'ggc-min-expand': args.gcc_gc_min_expand,
                                                'ggc-min-heapsize': args.gcc_gc_min_heapsize}
            result['preserved_incomplete_artifacts'] = preserved
            result['retry_scope'] = 'Only GCC garbage collection frequency and dependency-file emission differ from the generated command; production source and generated-code options are unchanged.'
        elif args.phase == 'link-original':
            command, cwd = original_command(build)
            result['original_command'] = command.copy()
            result['dependency_module_adjustments'] = []
            if args.headless_support:
                append_headless_support(command, build, result)
        elif args.phase == 'build-link-support':
            source, output = ROOT / 'src/nanosvg/nanosvg.h', build / 'headless-nanosvg.o'
            command = [read_cache(build)['CMAKE_CXX_COMPILER'], '-x', 'c++', '-std=c++17', '-O0', '-g0', '--coverage',
                       '-DNANOSVG_IMPLEMENTATION', '-c', str(source), '-o', str(output)]
            result['support_source'] = {'path': str(source), 'sha256': digest(source),
                                        'definition': 'Original NanoSVG header implementation, without replacement bodies'}
        elif args.phase == 'link-system-modules':
            require(args.failed_build_log is not None and args.failed_build_log.is_file(), 'Supply the retained failed original link/build log')
            failure = args.failed_build_log.read_text(errors='replace')
            require('cannot find -l' in failure or 'No rule to make target' in failure, 'Failure log must show an actual missing original module')
            command, cwd = original_command(build)
            result['original_command'] = command.copy()
            result['original_link_failure'] = {'path': str(args.failed_build_log.resolve()), 'sha256': digest(args.failed_build_log)}
            actual_modules, preserved, adjusted, step_inserted = [], [], [], False
            for arg in command:
                if arg in ['-l' + name for name in OCCT_REPLACED] or arg == '-lopencv_world':
                    original = available_link_library(command, cwd, dirs[:2], env, arg[2:])
                    if original is not None:
                        adjusted.append(arg)
                        preserved.append({'requested': arg, 'actual': str(original), 'sha256': digest(original)})
                        continue
                if arg in ['-l' + name for name in OCCT_REPLACED]:
                    path = available_link_library(command, cwd, dirs[:2], env, 'TKDESTEP')
                    require(path is not None, 'Original module ' + arg + ' is missing, and real TKDESTEP is unavailable')
                    actual_modules.append({'requested': arg, 'reason': 'original module absent from link search paths',
                                           'actual': [str(path)], 'sha256': [digest(path)], 'emitted_once': not step_inserted})
                    if not step_inserted:
                        adjusted.append(str(path))
                        step_inserted = True
                elif arg == '-lopencv_world':
                    components = []
                    for name in ['opencv_imgcodecs', 'opencv_imgproc', 'opencv_core']:
                        path = available_link_library(command, cwd, dirs[:2], env, name)
                        require(path is not None, 'opencv_world is missing, and real component ' + name + ' is unavailable')
                        adjusted.append(str(path))
                        components.append(path)
                    actual_modules.append({'requested': arg, 'reason': 'original module absent from link search paths',
                                           'actual': list(map(str, components)), 'sha256': [digest(path) for path in components]})
                else:
                    adjusted.append(arg)
            command = adjusted
            for directory in dirs[:2]:
                command += ['-L' + str(directory), '-Wl,-rpath-link,' + str(directory), '-Wl,-rpath,' + str(directory)]
            if args.headless_support:
                append_headless_support(command, build, result)
            result['dependency_module_adjustments'] = actual_modules
            result['preserved_original_modules'] = preserved
        elif args.phase == 'run-tests':
            command = [str(build / 'tests/libslic3r/libslic3r_tests'), '--reporter', args.reporter]
            cwd = ROOT / 'tests'
        result['command'], result['working_directory'] = command, str(cwd)
        result_path.write_text(json.dumps(result, indent=2) + '\n')
        print(shlex.join(command), flush=True)
        started = time.monotonic()
        with log.open('w') as stream:
            stream.write(shlex.join(command) + '\n')
            stream.flush()
            completed = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=args.timeout)
        result['seconds'], result['exit_code'] = round(time.monotonic() - started, 3), completed.returncode
        result['status'] = 'passed' if completed.returncode == 0 else 'failed'
        if os.name == 'posix':
            result['child_maxrss_native_units'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        if args.phase == 'compile-one' and completed.returncode == 0:
            result['retried_artifacts'] = [{'path': str(path), 'sha256': digest(path), 'bytes': path.stat().st_size}
                                          for path in [output, output.with_suffix('.gcno'), Path(str(output) + '.d')]]
        if args.phase == 'build-link-support' and completed.returncode == 0:
            result['support_object'] = {'path': str(output), 'sha256': digest(output)}
        if args.phase in ['link-original', 'link-system-modules'] and completed.returncode == 0:
            binary = cwd / command[command.index('-o') + 1]
            result['executable'] = {'path': str(binary.resolve()), 'sha256': digest(binary), 'bytes': binary.stat().st_size}
        if (build / 'CMakeCache.txt').exists():
            cache = read_cache(build)
            result['cmake_cache_sha256'] = digest(build / 'CMakeCache.txt')
            result['dependency_cache'] = {key: value for key, value in cache.items() if re.search(r'CGAL|OpenCV|OpenCASCADE|Boost|OpenVDB|CMAKE_CXX_COMPILER|CMAKE_C_COMPILER|OPENSSL', key) and not key.endswith('-ADVANCED')}
        object_dir = build / 'src/libslic3r/CMakeFiles/libslic3r.dir'
        result['compiled_core_objects'] = len(list(object_dir.rglob('*.cpp.o')))
        result['compiled_core_notes'] = len(list(object_dir.rglob('*.cpp.gcno')))
        result['core_archive'] = archive_manifest(build)
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result['status'], result['error'] = 'failed', str(error)
        if isinstance(error, subprocess.TimeoutExpired):
            result['timed_out'] = True
    if log.exists():
        result['log'], result['log_sha256'] = str(log), digest(log)
    result['finished_at_epoch_ns'] = time.time_ns()
    result_path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'result': str(result_path), 'status': result['status'], 'exit_code': result['exit_code'], 'error': result.get('error')}), flush=True)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
