#!/usr/bin/env python3
"""Install unchanged CGAL 5.4 package headers into an existing dependency prefix.

The Git source archive stores public headers in separate package directories.
This reproduces the non-Qt include installation in CGAL's own
Installation/CMakeLists.txt without configuring its optional documentation.
Every installed byte is bound to the pinned source tree in the manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cgal-source', required=True, type=Path)
    parser.add_argument('--deps-prefix', required=True, type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--mode', choices=['hardlink', 'copy'], default='hardlink')
    args = parser.parse_args()
    source, prefix = args.cgal_source.resolve(), args.deps_prefix.resolve()
    destination = prefix / 'usr/include'
    require(destination.is_dir(), 'Dependency prefix must already contain usr/include')
    version = source / 'Installation/include/CGAL/version.h'
    require(version.is_file(), 'Expected original CGAL Git package layout')
    require(re.search(r'^#define CGAL_VERSION 5\.4$', version.read_text(), re.M) is not None,
            'Only the exact CGAL 5.4 source version is supported')
    install_rules = source / 'Installation/CMakeLists.txt'
    require(install_rules.is_file(), 'Missing original CGAL installation rules')
    packages = [path for path in sorted(source.iterdir()) if path.is_dir() and
                (path / 'package_info' / path.name / 'maintainer').is_file()]
    headers: dict[str, dict] = {}
    for package in packages:
        include = package / 'include'
        for header in sorted((include / 'CGAL').rglob('*')):
            if not header.is_file():
                continue
            relative = header.relative_to(include)
            if '.svn' in relative.parts or 'Qt' in relative.parts:
                continue
            key = relative.as_posix()
            value = digest(header)
            if key in headers:
                require(headers[key]['sha256'] == value, 'Conflicting source header: ' + key)
                headers[key]['sources'].append(header.relative_to(source).as_posix())
            else:
                headers[key] = {'sha256': value, 'bytes': header.stat().st_size,
                                'sources': [header.relative_to(source).as_posix()]}
    require(headers and 'CGAL/Exact_predicates_exact_constructions_kernel.h' in headers,
            'Required original public headers are missing')
    # Reject a mixed-version destination before writing any new file.
    if (destination / 'CGAL').exists():
        existing = [path for path in (destination / 'CGAL').rglob('*') if path.is_file()]
        for path in existing:
            relative = path.relative_to(destination).as_posix()
            require(relative in headers, 'Unexpected existing CGAL header: ' + str(path))
            require(digest(path) == headers[relative]['sha256'], 'Existing CGAL header differs: ' + str(path))
    for relative, record in headers.items():
        target = destination / relative
        original = source / record['sources'][0]
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file():
            record['installation'] = 'existing-identical'
        elif args.mode == 'hardlink':
            try:
                os.link(original, target)
                record['installation'] = 'hardlink'
            except OSError as error:
                # Cross-filesystem dependency prefixes require actual copies.
                if error.errno != 18:
                    raise
                shutil.copy2(original, target)
                record['installation'] = 'copy-cross-filesystem'
        else:
            shutil.copy2(original, target)
            record['installation'] = 'copy'
        require(digest(target) == record['sha256'], 'Installed header changed: ' + str(target))
    result = {
        'schema_version': 1, 'status': 'passed', 'platform': sys.platform,
        'cgal_version': '5.4', 'source': str(source), 'destination': str(destination),
        'source_archive_sha256': 'd7605e0a5a5ca17da7547592f6f6e4a59430a0bc861948974254d0de43eab4c0',
        'archive_verification': 'Performed by dependency bootstrap before extraction; this helper verifies installed bytes against the extracted source.',
        'installation_rules_sha256': digest(install_rules), 'version_header_sha256': digest(version),
        'helper_sha256': digest(Path(__file__)), 'package_count': len(packages),
        'header_count': len(headers), 'header_bytes': sum(row['bytes'] for row in headers.values()),
        'excluded_paths': ['.svn', 'Qt'], 'production_sources_modified': False,
        'headers': headers,
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ['status', 'cgal_version', 'header_count', 'header_bytes', 'destination']}))


if __name__ == '__main__':
    main()
