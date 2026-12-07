#!/usr/bin/env python3
"""Append independently reviewed reference runs to the unchanged historical gate."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def counts(assessment):
    native = assessment['native']
    files = native['files']
    return {
        'accepted_native_python_reports': len(assessment['runs']),
        'measured_native_candidates': native['measured_files'],
        'total_native_candidates': native['candidate_files'],
        'changed_native_lines': native['emitted_changed_lines'],
        'changed_native_branches': native['emitted_changed_branches'],
        'emitted_native_functions': {
            'executed': sum(row.get('executed_functions', 0) for row in files),
            'total': sum(row.get('emitted_functions', 0) for row in files),
        },
        'whole_source_line_percent': native['whole_scope_line_percent'],
        'whole_source_branch_percent': native['whole_scope_branch_percent'],
        'eligible_for_rebase': assessment['eligible_for_rebase'],
        'invalid_evidence': assessment['invalid_evidence'],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--historical-invocation', type=Path, required=True)
    p.add_argument('--historical-assessment', type=Path, required=True)
    p.add_argument('--run', action='append', required=True, help='NAME=DIRECTORY')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    old = json.loads(a.historical_invocation.read_text())
    before = json.loads(a.historical_assessment.read_text())
    argv = list(old['argv'])
    if sha(argv[1]) != old['assessor_sha256']:
        raise ValueError('Historical assessor has changed')
    scope_path = Path(argv[argv.index('--scope') + 1])
    if sha(scope_path) != before['scope_sha256']:
        raise ValueError('Historical scope has changed')
    names = {row['name'] for row in before['runs']}
    reports = []
    for item in a.run:
        name, directory = item.split('=', 1)
        if name in names:
            raise ValueError('Duplicate report name: ' + name)
        names.add(name)
        directory = Path(directory).resolve()
        candidates = [directory / n for n in ('results.json', 'RESULT.json')]
        present = [f for f in candidates if f.is_file()]
        if len(present) != 1:
            raise ValueError('Expected one unambiguous run report: ' + str(directory))
        report = present[0]
        if json.loads(report.read_text()).get('status') != 'passed':
            raise ValueError('Unsuccessful report: ' + str(report))
        reports.append({'name': name, 'path': str(report), 'sha256': sha(report)})
        argv.extend(['--run', name + '=' + str(directory)])
    all_bindings = old['bound_reports'] + reports
    for row in all_bindings:
        if sha(row['path']) != row['sha256']:
            raise ValueError('Input report identity changed before assessment: ' + row['path'])
    target = a.output / 'coverage-assessment.json'
    argv[argv.index('--output') + 1] = str(target.resolve())
    save(a.output / 'assessment-invocation.json', {
        'schema_version': 1, 'argv': argv, 'cwd': old['cwd'],
        'assessor_sha256': old['assessor_sha256'],
        'historical_invocation_sha256': sha(a.historical_invocation),
        'historical_assessment_sha256': sha(a.historical_assessment),
        'bound_reports': all_bindings,
        'reports_rewritten': False,
    })
    result = subprocess.run(argv, cwd=old['cwd'], capture_output=True, text=True)
    (a.output / 'assessor.stdout').write_text(result.stdout)
    (a.output / 'assessor.stderr').write_text(result.stderr)
    assessor_unchanged = sha(argv[1]) == old['assessor_sha256']
    scope_unchanged = sha(scope_path) == before['scope_sha256']
    changed_reports = [row['path'] for row in all_bindings if sha(row['path']) != row['sha256']]
    save(a.output / 'execution-receipt.json', {
        'finished_utc': datetime.now(timezone.utc).isoformat(),
        'exit_code': result.returncode, 'assessor_sha256': sha(argv[1]),
        'assessment_sha256': sha(target) if target.exists() else None,
        'runner_sha256': sha(__file__),
        'assessor_unchanged': assessor_unchanged, 'scope_unchanged': scope_unchanged,
        'bound_report_count_rechecked_before_and_after': len(all_bindings),
        'changed_input_reports': changed_reports,
    })
    if not assessor_unchanged or not scope_unchanged or changed_reports:
        raise RuntimeError('Assessment inputs changed during execution')
    if result.returncode not in (0, 2) or not target.is_file():
        raise RuntimeError('Assessor execution failed; inspect retained logs')
    after = json.loads(target.read_text())
    if after['invalid_evidence'] or {row['name'] for row in after['runs']} != names or len(after['runs']) != len(names):
        raise RuntimeError('New aggregate contains rejected or missing evidence')
    expected_reports = {row['name']: row['sha256'] for row in all_bindings if row['name'] != 'formal'}
    if {row['name']: row['report_sha256'] for row in after['runs']} != expected_reports:
        raise RuntimeError('Accepted native report identities changed')
    proofs_before = before['formal']['validated_native_comparisons']
    proofs_after = after['formal']['validated_native_comparisons']
    proof_identity = lambda rows: {(row['path'], row['report_sha256']) for row in rows}
    if len(proofs_after) != len(proofs_before) or proof_identity(proofs_after) != proof_identity(proofs_before):
        raise RuntimeError('Historical proof report identities changed')
    if after['baseline'] != before['baseline'] or after['scope_sha256'] != before['scope_sha256']:
        raise RuntimeError('Baseline or scope changed in the aggregate')
    prior_files = {row['path']: row for row in before['native']['files']}
    delta_files = []
    metrics = ['status', 'emitted_changed_lines', 'covered_changed_lines',
               'emitted_changed_branches', 'covered_changed_branches',
               'emitted_functions', 'executed_functions']
    for row in after['native']['files']:
        prior = prior_files.get(row['path'], {})
        changes = {k: {'before': prior.get(k), 'after': row.get(k)}
                   for k in metrics if prior.get(k) != row.get(k)}
        if changes:
            delta_files.append({'path': row['path'], 'changes': changes})
    summary = {'schema_version': 1, 'before': counts(before), 'after': counts(after),
               'changed_file_measurements': delta_files,
               'assessment_sha256': sha(target), 'assessor_unchanged': True}
    save(a.output / 'coverage-comparison.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
