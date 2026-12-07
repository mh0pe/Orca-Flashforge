#!/usr/bin/env python3
"""Reconstructed tests of actual synchronization, ownership and event source."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SOURCE=ROOT/'src/slic3r/GUI/FlashForge'
sys.path.insert(0,str(HERE.parent))
import native_support as support
spec=importlib.util.spec_from_file_location('native_shared',HERE.parent/'multicom/run.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
CORE=['ComThreadPool.cpp','WaitEvent.cpp','ComCommandQue.cpp','ComCommand.cpp']
TARGETS=[*CORE,'ComThreadPool.hpp','WaitEvent.hpp','ComCommandQue.hpp','ComCommand.hpp','FreeInDestructor.h','Singleton.hpp','WanDevTokenMgr.hpp','MultiComEvent.cpp','MultiComEvent.hpp']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deps-prefix',type=Path)
    parser.add_argument('--build-dir',type=Path,default=ROOT/'build/flashforge-native')
    parser.add_argument('--cxx',default='g++');parser.add_argument('--gcov',default='gcov')
    parser.add_argument('--coverage',choices=('gcov','none'),default='gcov')
    parser.add_argument('--skip-mutations',action='store_true')
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy();prefix=args.deps_prefix.resolve() if args.deps_prefix else None
    result={'schema_version':1,'status':'failed','platform':sys.platform,'source_commit':support.BASELINE['fork_commit'],
            'checkout_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'reconstructed_after_reset':True,'historical_execution_reused':False,'production_source_modified':False,
            'eligible_for_rebase':False,'complete_source_inventory':False,'coverage_exclusions':[], 'mutations':[],
            'scope_notes':['Only actual original source and header bodies receive coverage credit.',
                'Queue get() is exercised without concurrent mutation because its implementation does not acquire a lock.',
                'Wait observation forwards the exact real pthread condition, mutex and deadline unchanged.',
                'Concurrency cases characterize observed schedules and do not prove general race freedom.',
                'Events that contain network pointers borrow them; value payloads and moved byte vectors are checked separately.',
                'Windows/macOS and unexecuted compiler exception alternatives remain uncovered.']}
    try:
        result['production_source_sha256']=support.bind_source([SOURCE/name for name in TARGETS]+[SOURCE/'MultiComDef.hpp',SOURCE/'FlashNetwork.h'])
        result['fixture_sha256']={str(path.relative_to(ROOT)):support.digest(path) for path in [HERE/'run.py',HERE/'test_native.cpp',HERE/'test_events.cpp',HERE.parent/'native_support.py',HERE.parent/'multicom/run.py']}
        wx_cxx,wx_lib=helpers.wx_flags(prefix)
        flags=['-std=c++17','-O0','-pthread',*wx_cxx];libraries=[*wx_lib,'-lboost_thread','-lboost_chrono','-lboost_system','-lboost_atomic','-pthread']
        if prefix:
            lib=prefix/'usr/lib/x86_64-linux-gnu';flags += [f'-I{prefix}/usr/include'];libraries += [f'-L{lib}',f'-Wl,-rpath,{lib}']
            env['LD_LIBRARY_PATH']=str(lib)+(os.pathsep+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
        instrument=['--coverage','-fprofile-abs-path','-fprofile-update=atomic'] if args.coverage=='gcov' else []
        for path in build.glob('*.gcda'):path.unlink()
        compiled=[]
        def compile_one(path,output,original=True,source=SOURCE):
            support.run([args.cxx,*flags,f'-I{source}',*(instrument if original else []),'-c',str(path),'-o',str(output)],output.with_suffix('.log'),env=env)
            return output
        core=[compile_one(SOURCE/name,build/(Path(name).stem+'.o')) for name in CORE]
        event=compile_one(SOURCE/'MultiComEvent.cpp',build/'MultiComEvent.o')
        driver=compile_one(HERE/'test_native.cpp',build/'test_native.o')
        event_driver=compile_one(HERE/'test_events.cpp',build/'test_events.o')
        compiled=[*core,event,driver,event_driver]
        results=[];binary_hashes={}
        for name,objects,extra in [('native',[driver,*core],['-Wl,--wrap=pthread_cond_timedwait']),('events',[event_driver,event],[])]:
            binary=build/('test_'+name)
            support.run([args.cxx,*instrument,*map(str,objects),*libraries,*extra,'-o',str(binary)],build/(name+'-link.log'),env=env)
            output=support.run([str(binary)],build/(name+'-run.log'),env=env,timeout=35)
            match=re.search(r'PASS '+name+r' cases=(\d+) assertions=(\d+)',output)
            if match is None:raise RuntimeError('Missing actual successful summary: '+name)
            results.append({'suite':name,'cases':int(match[1]),'assertions':int(match[2])})
            binary_hashes[binary.name]=support.digest(binary)
        result.update({'components':results,'cases_passed':sum(r['cases'] for r in results),'assertions_passed':sum(r['assertions'] for r in results),'binary_sha256':binary_hashes})
        if args.coverage=='gcov':
            result['coverage']=support.collect(build,compiled,[SOURCE/name for name in TARGETS],args.gcov)
            result['raw_coverage_artifacts_sha256']=result['coverage']['raw_artifacts']
        if not args.skip_mutations:
            variants=[('priority_reversed','ComCommandQue.cpp','if (it->priority <= priority) {\n            break;','if (it->priority >= priority) {\n            break;','native'),
                      ('wait_success_lost','WaitEvent.cpp','== boost::cv_status::no_timeout','!= boost::cv_status::no_timeout','native'),
                      ('singleton_identity_lost','Singleton.hpp','return s_inst;','return nullptr;','native'),
                      ('post_event_code_lost','MultiComEvent.hpp',', code(_code)',', code(0)','events')]
            for name,filename,before,after,suite in variants:
                stage=build/'mutants'/name;stage.mkdir(parents=True,exist_ok=True)
                for path in SOURCE.iterdir():
                    if path.suffix in ('.h','.hpp') or path.name in CORE+['MultiComEvent.cpp']:shutil.copyfile(path,stage/path.name)
                source=stage/filename;text=source.read_text()
                if text.count(before)!=1:raise RuntimeError('Mutation anchor is not unique: '+name)
                source.write_text(text.replace(before,after))
                sources=[stage/name for name in CORE] if suite=='native' else [stage/'MultiComEvent.cpp']
                sources.append(HERE/('test_native.cpp' if suite=='native' else 'test_events.cpp'))
                objects=[compile_one(path,stage/(path.stem+'.o'),False,stage) for path in sources]
                binary=stage/'test_mutant';extra=['-Wl,--wrap=pthread_cond_timedwait'] if suite=='native' else []
                support.run([args.cxx,*map(str,objects),*libraries,*extra,'-o',str(binary)],stage/'link.log',env=env)
                output=support.run([str(binary)],stage/'run.log',env=env,timeout=35,expected_code=1)
                if 'FAIL '+suite+':' not in output:raise RuntimeError('Mutant was not rejected by a semantic assertion: '+name)
                result['mutations'].append({'name':name,'status':'rejected_by_assertion','source_sha256':support.digest(source),'run_log_sha256':support.digest(stage/'run.log'),'instrumented':False})
        for relative,expected in result.get('raw_coverage_artifacts_sha256',{}).items():
            if support.digest(build/relative)!=expected:raise RuntimeError('Original profile changed during mutation test')
        result['artifact_sha256']={**result.get('raw_coverage_artifacts_sha256',{}),**binary_hashes,
             **{str(path.relative_to(build)):support.digest(path) for path in build.glob('*-run.log')}}
        result['status']='passed'
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:result['error']=str(error)
    (build/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:result[key] for key in ('status','cases_passed','assertions_passed','error') if key in result},indent=2))
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
