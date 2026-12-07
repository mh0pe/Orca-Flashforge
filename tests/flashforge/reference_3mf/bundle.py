#!/usr/bin/env python3
"""Export closed native evidence, isolated controls, and original attribution.

Adds an outer inventory without rewriting the native execution result. The
attribution files are checked against the unchanged public corpus manifest.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--attempt', type=Path, action='append', default=[])
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--transport-receipt', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    files = {}
    report_identities = {}

    def retain(archive_path, local_path, expected=None):
        local_path = Path(local_path)
        assert not Path(archive_path).is_absolute() and '..' not in Path(archive_path).parts
        actual = digest(local_path)
        if expected: assert actual == expected, 'Evidence hash changed: ' + str(local_path)
        if archive_path in files: assert files[archive_path]['sha256'] == actual
        files[archive_path] = {'local_path': str(local_path), 'sha256': actual, 'bytes': local_path.stat().st_size}

    def retain_run(prefix, directory, required_status):
        directory = directory.resolve()
        report_path = directory / 'RESULT.json'
        report = json.loads(report_path.read_text())
        assert report['status'] == required_status
        report_identities[prefix] = {'status': report['status'], 'report_sha256': digest(report_path)}
        retain(prefix + '/RESULT.json', report_path)
        for relative, expected in report['artifact_sha256'].items():
            retain(prefix + '/' + relative, directory / relative, expected)
        return report

    positive = retain_run('reference_3mf', args.positive, 'passed')
    assert positive['all_registered_cases_passed'] is True and positive['verification_complete'] is True
    controls = retain_run('assertion-controls', args.controls, 'assertion_controls_passed')
    assert controls['positive_report_sha256'] == digest(args.positive / 'RESULT.json')
    assert controls['positive_binary_sha256'] == positive['binary_sha256']
    retain('assertion-controls/controls-source.py', HERE / 'controls.py',
           controls['fixture_files_sha256']['tests/flashforge/reference_3mf/controls.py'])
    for index, attempt in enumerate(args.attempt):
        retain_run('prior-attempts/%02d-%s' % (index+1, attempt.name), attempt, 'failed')
    manifest_path = args.corpus / 'manifest.json'
    assert digest(manifest_path) == positive['corpus_manifest_sha256']
    corpus = json.loads(manifest_path.read_text())
    source_ids = {'3mf-consortium', '3mf-conformance', 'project-examples'}
    sidecars = []
    for row in corpus['files']:
        path = Path(row['path'])
        if len(path.parts) >= 3 and path.parts[0] == 'sources' and path.parts[1] in source_ids and path.name in ['LICENSE', 'README.md']:
            name = 'reference_3mf/reference-inputs/' + row['path']
            retain(name, args.corpus / row['path'], row['sha256'])
            sidecars.append(name)
    assert len(sidecars) == 7
    for name in ['README.md', 'bundle.py']:
        retain('fixture/' + name, HERE / name)
    retain('transport-replay-receipt.json', args.transport_receipt)
    outer = {'schema_version': 1, 'source_commit': positive['source_commit'],
             'positive_cases': len(positive['cases']), 'positive_assertions': positive['assertions'],
             'raw_original_gcc_reports': len(positive['raw_coverage_artifacts_sha256']),
             'oracle_sensitivity_controls': len(controls['controls']), 'production_mutations': 0,
             'control_profiles_excluded_from_positive_evidence': True,
             'original_native_reports_modified': False,
             'attribution_sidecars': sidecars, 'reports': report_identities,
             'files': {name: {k: value[k] for k in ['sha256', 'bytes']} for name, value in sorted(files.items())}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, value in sorted(files.items()): archive.write(value['local_path'], name)
        archive.writestr('EVIDENCE_MANIFEST.json', json.dumps(outer, indent=2) + '\n')
    receipt = {'path': str(args.output), 'bytes': args.output.stat().st_size, 'sha256': digest(args.output),
               'bound_payloads': len(files), 'positive_report_sha256': digest(args.positive / 'RESULT.json'),
               'controls_report_sha256': digest(args.controls / 'RESULT.json')}
    args.output.with_suffix('.receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt), flush=True)

if __name__ == '__main__':
    main()
