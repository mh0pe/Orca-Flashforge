#!/usr/bin/env python3
"""Fresh source-bound MultiComUtils tests; run.py remains an unchanged shared API."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SOURCE=ROOT/'src/slic3r/GUI/FlashForge'
sys.path.insert(0,str(HERE.parent))
import native_support as support
spec=importlib.util.spec_from_file_location('multicom_shared',HERE/'run.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deps-prefix',type=Path)
    parser.add_argument('--build-dir',type=Path,default=ROOT/'build/flashforge-multicom')
    parser.add_argument('--cxx',default='g++');parser.add_argument('--gcov',default='gcov')
    parser.add_argument('--coverage',choices=('gcov','none'),default='gcov')
    parser.add_argument('--skip-mutations',action='store_true')
    args=parser.parse_args();build=args.build_dir.resolve();build.mkdir(parents=True,exist_ok=True)
    prefix=args.deps_prefix.resolve() if args.deps_prefix else None;env=os.environ.copy()
    result={'schema_version':1,'status':'failed','platform':sys.platform,'source_commit':support.BASELINE['fork_commit'],
            'checkout_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'reconstructed_after_reset':True,'historical_execution_reused':False,'production_source_modified':False,
            'eligible_for_rebase':False,'complete_source_inventory':False,'coverage_exclusions':[],'mutations':[],
            'scope_notes':['The complete unchanged MultiComUtils.cpp is instrumented; no target function is replaced or discarded.',
                'Typed network callbacks and ordinary actual-class manager/network constructors are explicit uninstrumented collaborators.',
                'Original WaitEvent.cpp and ComThreadPool.cpp are linked as uninstrumented support.',
                'Real wxWidgets performs UTF-8 filename conversion. An external time() wrapper supplies two distinguishable samples before/inside the request.',
                'A scoped replaceable operator new injects allocation failures only after external result creation, or at material-vector construction.',
                'Caller outputs on protocol errors are initialized sentinels. No safety of an uninitialized caller token is claimed.',
                'Raw compiler exception branches remain in the denominator; proprietary protocol/hardware and Windows/macOS behavior are not covered.'],
            'source_findings':['Password/SMS message guards capture nullptr before the callback assigns the returned string; the actual free callback therefore receives nullptr and the message allocation remains outstanding.',
                'If copying a returned password/SMS-token message throws, the token cleanup guard has not been constructed and the returned token also remains outstanding.',
                'MQTT common topics append to the existing output vector rather than replace it.',
                'Material conversion borrows input string storage and does not extend its lifetime.']}
    try:
        source_paths=[path for path in SOURCE.iterdir() if path.suffix in ('.hpp','.h')]
        source_paths += [SOURCE/name for name in ('MultiComUtils.cpp','WaitEvent.cpp','ComThreadPool.cpp')]
        result['source_sha256']=support.bind_source(source_paths)
        fixture_paths=[HERE/name for name in ('run.py','run_suite.py','fixture.hpp','collaborators.cpp','test_multicom.cpp','allocation_fault.cpp')]+[HERE.parent/'native_support.py']
        result['fixture_sha256']={str(path.relative_to(ROOT)):support.digest(path) for path in fixture_paths}
        helpers.initialization(build)
        cxx,libs=helpers.wx_flags(prefix);flags=['-std=c++17','-O0','-pthread',*cxx,'-include','wx/string.h',f'-I{SOURCE}',f'-I{HERE}',f'-I{build}']
        libraries=[*libs,'-lboost_thread','-lboost_chrono','-lboost_system','-lboost_atomic','-pthread']
        if prefix:
            lib=prefix/'usr/lib/x86_64-linux-gnu';flags += [f'-I{prefix}/usr/include'];libraries += [f'-L{lib}',f'-Wl,-rpath,{lib}']
            env['LD_LIBRARY_PATH']=str(lib)+(os.pathsep+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
        instrument=['--coverage','-fprofile-abs-path','-fprofile-update=atomic'] if args.coverage=='gcov' else []
        for path in build.glob('*.gcda'):path.unlink()
        target=build/'MultiComUtils.o'
        support.run([args.cxx,*flags,*instrument,'-c',str(SOURCE/'MultiComUtils.cpp'),'-o',str(target)],build/'compile-target.log',env=env)
        objects=[]
        for path in [HERE/'test_multicom.cpp',HERE/'collaborators.cpp',HERE/'allocation_fault.cpp',SOURCE/'WaitEvent.cpp',SOURCE/'ComThreadPool.cpp']:
            obj=build/(path.stem+'.o');support.run([args.cxx,*flags,'-c',str(path),'-o',str(obj)],build/(path.stem+'-compile.log'),env=env);objects.append(obj)
        binary=build/'test_multicom'
        support.run([args.cxx,*instrument,str(target),*map(str,objects),*libraries,'-Wl,--wrap=time','-o',str(binary)],build/'link.log',env=env)
        output=support.run([str(binary)],build/'run.log',env=env,timeout=45)
        match=re.search(r'PASS multicom cases=(\d+) assertions=(\d+)',output)
        if match is None:raise RuntimeError('Missing successful execution summary')
        result.update({'cases_passed':int(match[1]),'assertions_passed':int(match[2]),'binary':str(binary.relative_to(ROOT)) if binary.is_relative_to(ROOT) else str(binary),'binary_sha256':support.digest(binary)})
        if args.coverage=='gcov':
            result['coverage']=support.collect(build,[target],[SOURCE/'MultiComUtils.cpp'],args.gcov)
            result['raw_coverage_artifacts_sha256']=result['coverage']['raw_artifacts']
        if not args.skip_mutations:
            original=(SOURCE/'MultiComUtils.cpp').read_text()
            variants=[('lan_keeps_old_entries','    devInfos.clear();','    /* deliberately retain old output */',1),
                      ('password_copies_wrong_token','    tokenData.accessToken = fnetTokenData->accessToken;','    tokenData.accessToken = fnetTokenData->refreshToken;',3),
                      ('memory_loses_callback','url.c_str(), &fileData, callback, callbackData, msConnectTimeout, msTimeout','url.c_str(), &fileData, nullptr, callbackData, msConnectTimeout, msTimeout',1),
                      ('material_slot_uses_tool','ret[i].slotId = comMaterialMapping.slotId;','ret[i].slotId = comMaterialMapping.toolId;',1),
                      ('mqtt_clears_old_topics','    mqttConfig.userTopic = fnetMqttConfig->userTopic;','    mqttConfig.commonTopics.clear();\n    mqttConfig.userTopic = fnetMqttConfig->userTopic;',1)]
            for name,before,after,count in variants:
                if original.count(before)!=count:raise RuntimeError('Unexpected mutation anchor count: '+name)
                stage=build/'mutants'/name;stage.mkdir(parents=True,exist_ok=True);source=stage/'MultiComUtils.cpp';source.write_text(original.replace(before,after,1));obj=stage/'MultiComUtils.o';exe=stage/'test_multicom'
                support.run([args.cxx,*flags,'-c',str(source),'-o',str(obj)],stage/'compile.log',env=env)
                support.run([args.cxx,str(obj),*map(str,objects),*libraries,'-Wl,--wrap=time','-o',str(exe)],stage/'link.log',env=env)
                output=support.run([str(exe)],stage/'run.log',env=env,timeout=45,expected_code=1)
                if 'FAIL multicom:' not in output:raise RuntimeError('Mutation was not rejected by an actual assertion: '+name)
                result['mutations'].append({'name':name,'status':'rejected_by_assertion','source_sha256':support.digest(source),'run_log_sha256':support.digest(stage/'run.log'),'instrumented':False})
        for relative,expected in result.get('raw_coverage_artifacts_sha256',{}).items():
            if support.digest(build/relative)!=expected:raise RuntimeError('Original profile changed during mutation test: '+relative)
        result['artifact_sha256']={**result.get('raw_coverage_artifacts_sha256',{}),binary.name:support.digest(binary),'run.log':support.digest(build/'run.log'),'network_initializers.inc':support.digest(build/'network_initializers.inc')}
        result['status']='passed'
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:result['error']=str(error)
    (build/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:result[key] for key in ('status','cases_passed','assertions_passed','error') if key in result},indent=2))
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
