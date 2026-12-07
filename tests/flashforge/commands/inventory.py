#!/usr/bin/env python3
"""Independently enumerate explicit bodies in original communication sources.

This inventory is restricted to one Linux/C++17 configuration. It establishes
neither other preprocessing/platform configurations nor template completeness.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess
from clang import cindex
from build_support import ROOT, SOURCE, PIN, shared

PROFILES={
    'commands':['ComCommand.hpp'],
    'connection':['ComConnection.cpp','ComConnection.hpp','ComCommandQue.cpp'],
    'wan_connection':['ComWanConn.cpp'],
    'communication_helper':['MultiComHelper.cpp'],
}
FUNCTIONS={cindex.CursorKind.FUNCTION_DECL,cindex.CursorKind.CXX_METHOD,cindex.CursorKind.CONSTRUCTOR,
           cindex.CursorKind.DESTRUCTOR,cindex.CursorKind.CONVERSION_FUNCTION,cindex.CursorKind.FUNCTION_TEMPLATE}
BODIES={cindex.CursorKind.COMPOUND_STMT,cindex.CursorKind.CXX_TRY_STMT}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def position(point):return {'line':point.line,'column':point.column}
def qualified(cursor):
    names=[]
    while cursor and cursor.kind!=cindex.CursorKind.TRANSLATION_UNIT:
        if cursor.displayname:names.append(cursor.displayname)
        cursor=cursor.semantic_parent
    return '::'.join(reversed(names))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deps-prefix',type=Path)
    parser.add_argument('--resource-dir',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,help='Write profile directories here instead of replacing the suite inventories')
    parser.add_argument('--profile',choices=['all',*PROFILES],default='all')
    args=parser.parse_args()
    if subprocess.run(['git','diff','--quiet',PIN,'--','src'],cwd=ROOT).returncode:
        raise RuntimeError('Production source differs from frozen baseline')
    resource=args.resource_dir.resolve()
    if not (resource/'include/stddef.h').is_file():raise RuntimeError('Missing genuine compiler resource headers')
    includes,_=shared.wx_flags(args.deps_prefix.resolve() if args.deps_prefix else None)
    flags=['-x','c++','-std=c++17',f'-resource-dir={resource}',f'-I{ROOT/"src"}','-include','wx/string.h',*includes]
    if args.deps_prefix:flags.append(f'-I{args.deps_prefix.resolve()/"usr/include"}')
    for profile,names in PROFILES.items():
        if args.profile not in ('all',profile):continue
        if not (ROOT/'tests/flashforge'/profile).is_dir():continue
        profile_flags=flags+(['-include','wx/event.h','-include','boost/log/trivial.hpp','-DBOOST_LOG_DYN_LINK'] if profile=='communication_helper' else [])
        report={'schema_version':1,'source_commit':PIN,'platform':'linux','configuration':'C++17, real wx GTK Unicode headers',
                'generator_sha256':digest(Path(__file__).resolve()),'libclang_package_version':importlib.metadata.version('libclang'),
                'resource_directory':str(resource),'arguments':profile_flags,'complete_source_inventory':False,'eligible_for_rebase':False,
                'limitations':['Only active explicit source bodies in these files and this configuration are inventoried.',
                               'GCC source-span ABI matches are observations, not equivalence proofs.',
                               'Implicit generated bodies, other platforms and all template instantiations are not established.'],'files':[]}
        for name in names:
            path=SOURCE/name;tu=cindex.Index.create().parse(str(path),args=profile_flags,options=cindex.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)
            diagnostics=[{'severity':d.severity,'message':str(d)} for d in tu.diagnostics]
            valid=not any(d['severity']>=cindex.Diagnostic.Error for d in diagnostics)
            if not valid:raise RuntimeError(json.dumps(diagnostics,indent=2))
            obligations=[]
            def visit(cursor):
                if cursor.location.file and Path(cursor.location.file.name).resolve()!=path:return
                if cursor.kind in FUNCTIONS and cursor.location.file and cursor.is_definition():
                    bodies=[child for child in cursor.get_children() if child.kind in BODIES]
                    if bodies:obligations.append({'name':qualified(cursor),'kind':cursor.kind.name,'usr':cursor.get_usr(),
                        'mangled_name':cursor.mangled_name,'definition_extent':{'start':position(cursor.extent.start),'end':position(cursor.extent.end)},
                        'body_extents':[{'start':position(body.extent.start),'end':position(body.extent.end)} for body in bodies]})
                for child in cursor.get_children():visit(child)
            visit(tu.cursor)
            report['files'].append({'path':str(path.relative_to(ROOT)),'source_sha256':digest(path),'parse_valid':True,
                                    'diagnostics':diagnostics,'explicit_bodies':len(obligations),'obligations':obligations})
        output=args.output_dir.resolve() if args.output_dir else ROOT/'tests/flashforge'
        target=output/profile/'source-obligations.json';target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(report,indent=2)+'\n')
        print(profile,[(file['path'],file['explicit_bodies']) for file in report['files']])
if __name__=='__main__':main()
