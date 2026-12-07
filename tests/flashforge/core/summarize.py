#!/usr/bin/env python3
"""Bind a fresh original-core run, raw branch coverage, mutation controls and proofs."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def changed_lines(base, path):
    diff = subprocess.check_output(['git', 'diff', '--no-ext-diff', '--unified=0', base, '--', path], cwd=ROOT, text=True)
    selected = set()
    for match in re.finditer(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@', diff, re.MULTILINE):
        start, count = int(match.group(1)), int(match.group(2) or 1)
        selected.update(range(start, start + count))
    return selected


def metrics(lines):
    branches = [branch for line in lines for branch in line.get('branches', [])]
    return {'lines': len(lines), 'covered_lines': sum(line['count'] > 0 for line in lines),
            'branches': len(branches), 'covered_branches': sum(branch['count'] > 0 for branch in branches)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive-run', type=Path, required=True)
    parser.add_argument('--negative-controls', type=Path, required=True)
    parser.add_argument('--contracts', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('observed-result.json'))
    args = parser.parse_args()
    positive_file = args.positive_run.resolve() / 'RESULT.json'
    positive = json.loads(positive_file.read_text())
    require(positive['status'] == 'passed' and positive['all_registered_cases_passed'], 'Fresh complete positive suite must pass')
    registered = positive['registered_cases']
    require(len(registered) == len(set(registered)) == len(positive['cases']), 'Incomplete or repeated positive case census')
    require({row['name'] for row in positive['cases']} == set(registered) and all(row['status'] == 'passed' for row in positive['cases']), 'Positive case census mismatch')
    require(digest(positive_file.parent / 'core_tests') == positive['binary_sha256'], 'Positive binary changed')
    for path, expected in positive['source_sha256'].items():
        require(digest(ROOT / path) == expected, 'Original source identity changed: ' + path)
    for profile in positive['profiles']:
        require(digest(profile['notes']) == profile['notes_sha256'], 'Compiler notes changed')
        if profile['data']:
            require(digest(profile['data']) == profile['data_sha256'], 'Coverage counters changed')
    evidence = {}
    for name, directory in [('negative_controls', args.negative_controls), ('contracts', args.contracts)]:
        path = directory.resolve() / 'RESULT.json'
        record = json.loads(path.read_text())
        require(record['status'] == 'passed', name + ' did not pass')
        require(record['positive_result_sha256'] == digest(positive_file), name + ' binds a different positive run')
        evidence[name] = {'path': str(path), 'sha256': digest(path), 'result': record}
    coverage_file = Path(positive['coverage_report'])
    require(digest(coverage_file) == positive['coverage_sha256'], 'Raw coverage changed')
    coverage = json.loads(coverage_file.read_text())
    baseline = json.loads((ROOT / 'tests/flashforge/baseline.json').read_text())
    require(baseline['fork_commit'] == positive['source_commit'], 'Baseline fork identity mismatch')
    subprocess.run(['git', 'diff', '--exit-code', positive['source_commit'], '--', 'src'], cwd=ROOT, check=True)
    rows, uncovered = [], []
    total = {'lines': 0, 'covered_lines': 0, 'branches': 0, 'covered_branches': 0}
    selected_total = dict(total)
    for file in coverage['files']:
        path = file['file']
        if Path(path).is_absolute():
            path = str(Path(path).relative_to(ROOT))
        changed = changed_lines(baseline['content_reference'], path)
        lines = file['lines']
        selected = [line for line in lines if line['line_number'] in changed]
        whole, custom = metrics(lines), metrics(selected)
        for key in total:
            total[key] += whole[key]
            selected_total[key] += custom[key]
        for line in selected:
            for index, branch in enumerate(line.get('branches', [])):
                if branch['count'] == 0:
                    uncovered.append({'file': path, 'line': line['line_number'], 'branch_index': index, 'raw_branch': branch})
        rows.append({'file': path, 'source_sha256': digest(ROOT / path), 'file_emissions': whole,
                     'changed_emissions': custom, 'changed_lines_without_emitted_counter': sorted(changed - {line['line_number'] for line in lines}),
                     'uncovered_changed_lines': [line['line_number'] for line in selected if line['count'] == 0]})
    result = {'schema_version': 1, 'status': 'observed', 'source_commit': positive['source_commit'],
              'content_reference': baseline['content_reference'], 'positive_result': str(positive_file),
              'positive_result_sha256': digest(positive_file), 'coverage': str(coverage_file), 'coverage_sha256': digest(coverage_file),
              'all_registered_cases_passed': True, 'case_count': len(registered),
              'assertions': sum(row['report']['assertions'] for row in positive['cases']),
              'selected_file_emissions': total, 'selected_changed_emissions': selected_total,
              'uncovered_changed_branches': uncovered, 'files': rows, 'supporting_evidence': evidence,
              'whole_custom_scope_coverage_claimed': False, 'eligible_for_rebase': False,
              'scope': 'Only compiler emissions in selected original core translation units and headers. Uninstrumented bodies and omitted files remain obligations. All emitted branches, including exception edges, are retained.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ['case_count', 'assertions', 'selected_changed_emissions', 'eligible_for_rebase']}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
