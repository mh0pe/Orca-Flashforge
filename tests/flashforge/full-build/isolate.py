#!/usr/bin/env python3
"""Run each actual registered inherited Catch case in its own process.

This is diagnostic inherited-suite evidence. Its profiles are deliberately kept
outside the selected custom-core coverage tree. A crash or a no-assertion case is
reported explicitly and never silently converted into a coverage success.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def no_core_dump():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core-build-dir', type=Path, default=ROOT / 'build/full-coverage')
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--deps-prefix', type=Path, required=True)
    parser.add_argument('--case', action='append')
    parser.add_argument('--timeout', type=int, default=300)
    args = parser.parse_args()
    full, build, deps = args.core_build_dir.resolve(), args.build_dir.resolve(), args.deps_prefix.resolve()
    require(not build.exists() or not any(build.iterdir()), 'Use a fresh empty result directory')
    build.mkdir(parents=True, exist_ok=True)
    records = [(path, json.loads(path.read_text())) for path in full.glob('probe-link-*.json')]
    records = [(path, row) for path, row in records if row.get('status') == 'passed' and row.get('exit_code') == 0 and row.get('headless_link_support')]
    require(records, 'Successful fresh original-core link evidence is required')
    _, provenance = max(records, key=lambda pair: pair[1].get('finished_at_epoch_ns', pair[0].stat().st_mtime_ns))
    binary = Path(provenance['executable']['path'])
    require(digest(binary) == provenance['executable']['sha256'], 'Inherited executable identity changed')
    subprocess.run(['git', 'diff', '--exit-code', provenance['source_commit'], '--', 'src'], cwd=ROOT, check=True)
    env = dict(os.environ)
    env.update(LD_LIBRARY_PATH=':'.join([str(deps/'usr/lib/x86_64-linux-gnu'), str(deps/'usr/lib'), str(full/'src/clipper2')]),
               GCOV_PREFIX=str(build/'uncredited-profiles'), GCOV_PREFIX_STRIP='0')
    command = [str(binary), '*', '--list-test-names-only', '--verbosity', 'high']
    discovered = subprocess.run(command, cwd=ROOT/'tests', env=env, capture_output=True, text=True, timeout=30)
    (build/'discovery.stdout').write_text(discovered.stdout)
    (build/'discovery.stderr').write_text(discovered.stderr)
    entries = [line.rsplit('\t@', 1) for line in discovered.stdout.splitlines() if '\t@' in line]
    names = [name[1:-1] if name.startswith('"#') and name.endswith('"') else name for name, location in entries]
    require(names and len(set(names)) == len(names), 'Discovery contains no cases or duplicates')
    require(discovered.returncode == len(names) % 256, 'Catch discovery exit count does not match parsed registration count')
    selected = args.case or names
    require(len(selected) == len(set(selected)) and set(selected).issubset(names), 'Duplicate or unregistered requested case')
    result = {'schema_version': 1, 'status': 'running', 'source_commit': provenance['source_commit'],
              'executable_sha256': digest(binary), 'registered_cases': names,
              'discovery_command': command, 'discovery_exit_code': discovered.returncode,
              'discovery_stdout_sha256': digest(build/'discovery.stdout'), 'cases': [],
              'custom_coverage_creditable': False, 'whole_custom_scope_coverage_claimed': False}

    def save():
        (build/'RESULT.json').write_text(json.dumps(result, indent=2)+'\n')

    for index, name in enumerate(selected):
        stem = f'case-{index:03d}'
        xml, log = build/(stem+'.xml'), build/(stem+'.log')
        escaped = '"'+name.replace('\\','\\\\').replace('"','\\"')+'"'
        command = [str(binary), escaped, '--reporter', 'xml', '--out', str(xml)]
        record = {'name': name, 'command': command, 'status': 'running'}
        result['cases'].append(record)
        started = time.monotonic()
        try:
            with log.open('w') as stream:
                completed = subprocess.run(command, cwd=ROOT/'tests', env=env, stdout=stream, stderr=subprocess.STDOUT,
                                           timeout=args.timeout, preexec_fn=no_core_dump)
            record['exit_code'] = completed.returncode
            if completed.returncode < 0:
                record['status'] = 'crashed'
            else:
                tree = ET.parse(xml).getroot()
                executed = tree.findall('.//TestCase')
                require(len(executed) == 1 and executed[0].get('name') == name, 'Requested case did not execute exactly once')
                counts = tree.find('OverallResults')
                cases = tree.find('OverallResultsCases')
                require(counts is not None and cases is not None, 'Incomplete Catch XML result')
                record['assertions'] = {key: int(value) for key, value in counts.attrib.items() if key in ['successes','failures','expectedFailures']}
                record['case_results'] = {key: int(value) for key, value in cases.attrib.items() if key in ['successes','failures','expectedFailures']}
                require(sum(record['case_results'].values()) == 1, 'Catch final census does not contain exactly one case')
                if completed.returncode != 0 or record['assertions'].get('failures',0):
                    record['status'] = 'failed'
                elif record['assertions'].get('expectedFailures',0):
                    record['status'] = 'expected_failure'
                elif sum(record['assertions'].values()) == 0:
                    record['status'] = 'no_assertions'
                else:
                    record['status'] = 'passed'
        except subprocess.TimeoutExpired:
            record['status'] = 'timeout'
        except (RuntimeError, OSError, ValueError, ET.ParseError) as error:
            record['status'], record['error'] = 'invalid_result', str(error)
        record['seconds'] = round(time.monotonic()-started, 3)
        if log.exists():
            record['log'], record['log_sha256'] = str(log), digest(log)
        if xml.exists():
            record['xml'], record['xml_sha256'] = str(xml), digest(xml)
        save()
        print(name, record['status'], flush=True)
    result['all_registered_cases_executed'] = len(selected) == len(names) and set(selected) == set(names)
    result['counts_by_status'] = {status: sum(case['status'] == status for case in result['cases'])
                                  for status in sorted({case['status'] for case in result['cases']})}
    result['status'] = 'passed' if result['all_registered_cases_executed'] and all(row['status'] in ['passed','expected_failure','no_assertions'] for row in result['cases']) else 'failed'
    result['all_cases_have_assertions'] = not any(row['status'] == 'no_assertions' for row in result['cases'])
    save()
    print(json.dumps({'status': result['status'], 'counts_by_status': result['counts_by_status']}, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
