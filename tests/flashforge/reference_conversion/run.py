#!/usr/bin/env python3
"""Run retained OBJ/GLB references against complete frozen conversion sources."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from native_support import ROOT,BASELINE,bind_source,collect,digest,run
from oracle import verify
spec=importlib.util.spec_from_file_location('wx_native_helpers',HERE.parent/'multicom/run.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
SOURCE=ROOT/'src/slic3r/GUI/ConvertModel'
STEMS=['CMLoadObj','CMLoadGlb','ConvertModelUtils']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir',type=Path,required=True)
    parser.add_argument('--corpus',type=Path,required=True)
    parser.add_argument('--compiler',default='g++')
    parser.add_argument('--gcov',default='gcov')
    parser.add_argument('--compiler-prefix',type=Path)
    parser.add_argument('--compile-only',action='store_true')
    parser.add_argument('--skip-mutations',action='store_true')
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    if any(build.rglob('*.gcda')):raise RuntimeError('Use a fresh build directory; old and new profiles cannot be mixed')
    if (build/'results.json').exists():raise RuntimeError('Do not overwrite a completed report')
    manifest_path=HERE.parent/'reference_corpus/manifest.json'
    fixture_files=[Path(__file__),HERE/'oracle.py',HERE/'reference_driver.cpp',HERE.parent/'native_support.py',HERE.parent/'multicom/run.py',manifest_path]
    fixture_hashes={str(p.relative_to(ROOT)):digest(p) for p in fixture_files}
    for path in fixture_files:
        target=build/'fixture-snapshots'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    sources=[SOURCE/(stem+'.cpp') for stem in STEMS]+[ROOT/'src/libslic3r/Format/objparser.cpp',ROOT/'src/libslic3r/LocalesUtils.cpp']
    vendor=SOURCE/'tinygltf/tiny_gltf.cc'
    bound=sources+[vendor]+list(SOURCE.glob('*.hpp'))+list((SOURCE/'tinygltf').glob('*.*'))+[ROOT/'src/libslic3r/Format/objparser.hpp',ROOT/'src/libslic3r/LocalesUtils.hpp']
    source_hashes=bind_source(bound)
    flags=['-std=c++17','-O0','-g0','-fno-inline','-fno-omit-frame-pointer',
        '-include','cmath','-include','math.h','-include','climits','-include','cfloat',
        '-include','memory','-include','cassert',f'-I{SOURCE}',f'-I{ROOT/"src"}',
        f'-I{ROOT/"src/fast_float"}','-DBOOST_LOG_DYN_LINK','-I/usr/include/eigen3']
    wx_cxx,wx_libs=helpers.wx_flags(None);flags+=wx_cxx
    libs=wx_libs+['-lboost_log','-lboost_log_setup','-lboost_filesystem','-lboost_thread','-lboost_chrono','-lboost_atomic','-pthread']
    env=os.environ.copy()
    if args.compiler_prefix:
        lib=args.compiler_prefix.resolve()/'usr/lib/x86_64-linux-gnu'
        libs=[f'-L{lib}',f'-Wl,-rpath,{lib}']+libs
        env['LD_LIBRARY_PATH']=str(lib)+(':'+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
    coverage=['--coverage','-fprofile-update=atomic']
    compiler=subprocess.check_output([args.compiler,'--version'],text=True,env=env).splitlines()[0]
    dependency_packages=['libc6','libc6-dev','libstdc++6','libeigen3-dev','libboost-dev','libboost-log-dev','libwxgtk3.2-dev']
    dependencies={'compiler_version':subprocess.check_output([args.compiler,'--version'],text=True,env=env),
        'gcov_version':subprocess.check_output([args.gcov,'--version'],text=True,env=env),
        'wx_config_version':subprocess.check_output(['wx-config','--version'],text=True),
        'system_packages':subprocess.run(['dpkg-query','-W','-f=${Package} ${Version}\\n',*dependency_packages],capture_output=True,text=True).stdout,
        'compiler_prefix':str(args.compiler_prefix) if args.compiler_prefix else None}
    if args.compiler_prefix and (args.compiler_prefix/'package-receipt.json').is_file():
        dependencies['compiler_package_receipt']=json.loads((args.compiler_prefix/'package-receipt.json').read_text())
    (build/'dependency-manifest.json').write_text(json.dumps(dependencies,indent=2)+'\n')
    def compile_file(source,*,instrumented=True,fixture=False,destination=None):
        output=destination or build/(source.stem+'.o')
        run([args.compiler,*flags,*(coverage if instrumented else []),*(['-fno-access-control'] if fixture else []),
            '-c',str(source),'-o',str(output)],output.with_suffix('.compile.log'),env=env,timeout=480)
        return output
    objects=[]
    for source in sources:
        objects.append(compile_file(source))
    vendor_object=compile_file(vendor,instrumented=False)
    fixture=compile_file(HERE/'reference_driver.cpp',instrumented=False,fixture=True)
    binary=build/'reference-driver'
    run([args.compiler,'--coverage',*map(str,objects),str(vendor_object),str(fixture),*libs,'-o',str(binary)],build/'link.log',env=env)
    run(['ldd',str(binary)],build/'runtime-libraries.log',env=env)
    (build/'build-identity.json').write_text(json.dumps({'compiler':compiler,'compiler_sha256':digest(args.compiler) if Path(args.compiler).is_file() else None,
        'gcov_sha256':digest(args.gcov) if Path(args.gcov).is_file() else None,
        'flags':flags,'coverage_flags':coverage,'libs':libs,'source_sha256':source_hashes,
        'fixture_files_sha256_before_build':fixture_hashes,'reused_objects':False},indent=2)+'\n')
    if args.compile_only:
        print('COMPILED '+str(binary));return
    manifest=json.loads(manifest_path.read_text())
    corpus=build/'corpus';corpus.mkdir()
    shutil.copy2(manifest_path,corpus/'manifest.json')
    retained=[]
    for record in manifest['files']:
        if record['source'] not in ('assimp','khronos'):continue
        source=args.corpus/record['path']
        if digest(source)!=record['sha256'] or source.stat().st_size!=record['bytes']:
            raise RuntimeError('Reference identity mismatch: '+record['path'])
        target=corpus/record['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        retained.append(record)
    (build/'reference-inputs.json').write_text(json.dumps(retained,indent=2)+'\n')
    portable=build/'derived/spider-portable-layout';portable.mkdir(parents=True)
    original=corpus/'sources/assimp/test/models/OBJ'
    names=['spider.obj','spider.mtl','wal67ar_small.jpg','wal69ar_small.jpg','SpiderTex.jpg','drkwood2.jpg','engineflare1.jpg']
    aliases=[]
    for name in names:shutil.copy2(original/name,portable/name)
    for name in names[2:]:
        alias=portable/('.\\'+name);alias.symlink_to(name)
        aliases.append({'alias':str(alias.relative_to(build)),'target':name,'target_sha256':digest(portable/name)})
    terminated=build/'derived/spider-portable-terminated-mtl'
    shutil.copytree(portable,terminated,symlinks=True)
    original_mtl=(original/'spider.mtl').read_bytes()
    if original_mtl.endswith((b'\r',b'\n')):raise RuntimeError('Reference final-line condition changed')
    (terminated/'spider.mtl').write_bytes(original_mtl+b'\n')
    for name in names[2:]:
        aliases.append({'alias':str((terminated/('.\\'+name)).relative_to(build)),'target':name,'target_sha256':digest(terminated/name)})
    (build/'derived/mtl-terminator-derivation.json').write_text(json.dumps({
        'original':str((original/'spider.mtl').relative_to(build)),'original_sha256':digest(original/'spider.mtl'),
        'derived':str((terminated/'spider.mtl').relative_to(build)),'derived_sha256':digest(terminated/'spider.mtl'),
        'original_bytes':len(original_mtl),'derived_bytes':len(original_mtl)+1,
        'operation':'append exactly one LF byte to an unchanged copied MTL',
        'original_bytes_modified':False,'added_bytes_hex':'0a'},indent=2)+'\n')
    (build/'derived/alias-manifest.json').write_text(json.dumps({'kind':'Linux filename aliases for literal original Windows paths',
        'reference_bytes_modified':False,'aliases':aliases},indent=2)+'\n')
    cases=[{'name':c['id'],'kind':c['category'],'path':corpus/c['input'],'portable':False}
        for c in manifest['cases'] if c['category'] in ('obj','glb')]
    for path in sorted(original.rglob('*.mtl')):
        cases.append({'name':'mtl/'+str(path.relative_to(original)),'kind':'mtl','path':path,'portable':False})
    cases += [{'name':'assimp/spider-linux-filename-aliases','kind':'obj','path':portable/'spider.obj','portable':False},
              {'name':'assimp/spider-terminated-mtl-and-filename-aliases','kind':'obj','path':terminated/'spider.obj','portable':True},
              {'name':'assimp/spider-derived-valid-boundaries','kind':'boundaries','path':terminated/'spider.obj','portable':True},
              {'name':'khronos/BoxTextured-postparse-allocation-failures','kind':'glb_faults','path':corpus/'sources/khronos/Models/BoxTextured/glTF-Binary/BoxTextured.glb','portable':False}]
    observations=build/'observations';observations.mkdir()
    reports=[]
    positive_env=dict(env,GCOV_PREFIX=str(build),GCOV_PREFIX_STRIP=str(len(build.parts)-1))
    try:
        for number,case in enumerate(cases):
            stem=f'{number:02d}-'+case['name'].replace('/','_').replace('.','_')
            output=observations/(stem+'.json');log=observations/(stem+'.log')
            run([str(binary),case['kind'],str(case['path']),str(output)],log,env=positive_env)
            result=verify(case['kind'],case['path'],json.loads(output.read_text()),portable=case['portable'])
            report=dict(case=case['name'],status='passed',**result)
            reports.append(dict(name=case['name'],status='passed',exit_code=0,report=report,
                input=str(case['path'].relative_to(build)),output=str(output.relative_to(build)),log=str(log.relative_to(build))))
            print('PASS '+case['name']+' '+str(result['assertions']),flush=True)
    except Exception as error:
        (build/'failed-run.json').write_text(json.dumps({'status':'failed','source_sha256':source_hashes,
            'completed_cases':reports,'failed_case':case['name'],'error':str(error),'traceback':traceback.format_exc()},indent=2)+'\n')
        raise
    measured=collect(build,objects,sources,args.gcov)
    before={p.name:digest(p) for p in build.glob('*.gcda')}
    mutations=[]
    specifications=[('obj-position-stride','CMLoadObj','inData.vertexStride = sizeof(objData.coordinates[0]) * 7;','inData.vertexStride = sizeof(objData.coordinates[0]) * 3;','assimp/spider-terminated-mtl-and-filename-aliases'),
        ('glb-triangle-count','CMLoadGlb','inData.triangleCnt = glbData.vertexIndices.size() / 3;','inData.triangleCnt = glbData.vertexIndices.size() / 3 + 1;','khronos/BoxTextured')]
    if not args.skip_mutations:
        for name,stem,old,new,case_name in specifications:
            location=build/'mutants'/name;location.mkdir(parents=True)
            original_text=(SOURCE/(stem+'.cpp')).read_text()
            if original_text.count(old)!=1:raise RuntimeError('Mutation expression is not unique: '+name)
            mutant=location/(stem+'.cpp');mutant.write_text(original_text.replace(old,new))
            obj=compile_file(mutant,instrumented=False,destination=location/(stem+'.o'))
            replacement=[obj if item.stem==stem else item for item in objects]
            mutant_binary=location/'mutant-driver'
            run([args.compiler,'--coverage',*map(str,replacement),str(vendor_object),str(fixture),*libs,'-o',str(mutant_binary)],location/'link.log',env=env)
            case=next(c for c in cases if c['name']==case_name)
            output=location/'observation.json'
            mutant_env=dict(env,GCOV_PREFIX=str(location/'profiles'),GCOV_PREFIX_STRIP='0')
            run([str(mutant_binary),case['kind'],str(case['path']),str(output)],location/'run.log',env=mutant_env)
            try:verify(case['kind'],case['path'],json.loads(output.read_text()),portable=case['portable'])
            except AssertionError as error:
                failure=str(error)
                expected_label='OBJ view layout' if stem=='CMLoadObj' else 'GLB view layout'
                if expected_label not in failure:raise RuntimeError('Mutation failed the wrong assertion: '+failure)
                (location/'assertion-failure.txt').write_text(failure+'\n')
            else:raise RuntimeError('Mutation escaped the independent oracle: '+name)
            mutations.append({'name':name,'rejected':True,'status':'rejected_by_assertion','case':case_name,
                'assertion':expected_label,'source_sha256':digest(mutant),'binary_sha256':digest(mutant_binary),
                'log_sha256':digest(location/'assertion-failure.txt'),
                'source':str(mutant.relative_to(build)),'binary':str(mutant_binary.relative_to(build)),
                'observation':str(output.relative_to(build)),
                'run_log':str((location/'run.log').relative_to(build)),
                'assertion_failure_log':str((location/'assertion-failure.txt').relative_to(build)),
                'original_expression':old,'mutated_expression':new})
    if before!={p.name:digest(p) for p in build.glob('*.gcda')}:raise RuntimeError('Mutations changed positive profiles')
    bind_source(bound)
    if fixture_hashes!={str(p.relative_to(ROOT)):digest(p) for p in fixture_files}:raise RuntimeError('Fixture source changed during execution')
    for path in bound:
        target=build/'source-snapshots'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    artifact_hashes={str(p.relative_to(build)):digest(p) for p in sorted(build.rglob('*'))
        if p.is_file() and not ('mutants' in p.relative_to(build).parts and
            (p.suffix in ('.gcno','.gcda') or p.name.endswith('.gcov.json.gz')))}
    result={'schema_version':1,'suite':'reference_conversion','status':'passed' if not args.skip_mutations else 'incomplete',
        'verification_complete':not args.skip_mutations,'mutation_checks_skipped':args.skip_mutations,'fork_commit':BASELINE['fork_commit'],
        'platform':sys.platform,'compiler':compiler,'source_sha256':source_hashes,
        'fixture_files_sha256':fixture_hashes,
        'runner_sha256':digest(__file__),'native_support_sha256':digest(HERE.parent/'native_support.py'),
        'registered_cases':[c['name'] for c in cases],'all_registered_cases_passed':True,'cases':reports,
        'assertions':sum(c['report']['assertions'] for c in reports),'coverage':measured,'mutations':mutations,
        'artifact_sha256':artifact_hashes,'native_binaries':{'references':{'path':str(binary),'sha256':digest(binary)}},
        'production_source_unchanged':True,'original_reference_bytes_modified':False,
        'derived_input_manifest':'derived/mtl-terminator-derivation.json','branch_exclusions':[],
        'complete_source_inventory':False,'eligible_for_rebase':False,
        'limits':['Only this frozen conversion lane was executed; no total-fork completion claim.',
            'Reference compatibility and baseline defect characterizations are separate from standards conformance.',
            'OBJ parser ignores unterminated tails, malformed numeric rows, and three-component UVs.',
            'Native Linux spider import rejects literal Windows texture paths; aliases alone expose a dropped unterminated MTL record.',
            'A separate generated variant adds exactly one LF to a copied MTL; every original corpus byte is preserved.',
            'GLB loading requires textured materials, uses TEXCOORD_0, and the known valid-sampler guard leaves wraps unchanged.',
            'Two safe in-memory boundaries and two isolated allocation failures are derived from the real textured OBJ.',
            'An exhaustive bounded original BoxTextured post-parse allocation sweep retains every injected ordinal and exact successful restoration.',
            'A broad public-parser allocation diagnostic reached vendor termination and is retained separately without coverage credit.',
            'Parser support sources are retained as evidence but are outside the frozen changed-source scope.']}
    (build/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'cases':len(cases),'assertions':result['assertions'],'coverage':measured['totals'],'mutations_rejected':len(mutations)},indent=2))


if __name__=='__main__':main()
