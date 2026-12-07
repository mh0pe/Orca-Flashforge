#!/usr/bin/env python3
"""Execute unchanged MultiComMgr with actual wx dispatch and communication code."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from generate_plugin import generate

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SOURCE=ROOT/'src/slic3r/GUI/FlashForge'
PIN='c45cc8216c184574c36873314ae7caea67c7a1ad'
UNITS=('MultiComMgr','ComConnection','ComCommand','ComCommandQue','ComWanConn',
       'ComThreadPool','WaitEvent','WanDevMaintainThd','WanDevSendGcodeThd',
       'WanDevTokenMgr','MultiComUtils','MultiComEvent','MultiComHelper','FlashNetworkIntfc')
VARIANTS=(
 ('invalid_id_marked_valid','*valid = (it != m_ptrMap.left.end());','*valid = true;','!valid'),
 ('lost_rejected_command_ownership','ComCommandPtr commandPtr(command);','ComCommandPtr commandPtr;','destroyed==1'),
 ('duplicate_initialization_accepted','if (networkIntfc() != nullptr) {\n        return false;','if (networkIntfc() != nullptr) {\n        return true;','!manager->initalize(plugin,run_dir)'),
 ('wrong_first_device_id','return m_idNum++;','return ++m_idNum;','a==ComInvalidId+1'),
 ('wrong_ready_identity','idList.push_back(id);','idList.push_back(id + 1);','manager->getReadyDevList()==std::vector<com_id_t>{a}'),
 ('wrong_list_destination','devData.lanGcodeList = event.lanGcodeList;','devData.wanGcodeList = event.lanGcodeList;','manager->devData(a).lanGcodeList.gcodeCnt==2'),
 ('unauthorized_retried','ret == COM_OK || ret == COM_UNAUTHORIZED','ret == COM_OK','snapshot().profile_calls==profile_before+1'),
 ('network_survives_shutdown','m_wanDevMaintainThd.reset();\n    m_networkIntfc.reset();','m_wanDevMaintainThd.reset();\n    /* injected missing reset */','manager->networkIntfc()==nullptr'),
)
EXPECTED_CASES=('constructor_and_invalid_device_sentinel','uninitialized_public_guards',
 'invalid_command_ownership','missing_library_rollback','failed_external_initialization_rollback',
 'real_loader_and_worker_initialization','duplicate_initialization_guard',
 'actual_lan_worker_and_ready_event','distinct_device_identity_and_order',
 'replacement_detail_ownership_and_forwarding','gcode_list_replacement_and_forwarding',
 'command_ownership_and_abort_id_policy','wan_profile_retry_and_unauthorized_policy',
 'one_device_exit_releases_only_owned_data','actual_worker_shutdown_and_idempotent_uninitialization',
 'debug_file_policy_and_idle_send_abort')
CONTROL_PREFIX=(0,2,6,7,7,10,12,14)

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        while block:=stream.read(1024*1024):h.update(block)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir',type=Path,required=True)
    parser.add_argument('--skip-mutations',action='store_true')
    args=parser.parse_args(); build=args.build_dir.resolve()
    if build.exists():raise RuntimeError('A fresh build directory is required')
    build.mkdir(parents=True)
    result={'schema_version':2,'suite':'multicom_manager','status':'failed','source_commit':PIN,
      'platform':sys.platform,'coverage_mode':'gcov','coverage_credit':False,'eligible_for_rebase':False,
      'complete_application_instrumentation':False,'complete_source_inventory':False,
      'full_source_state_coverage_complete':False,'source_exclusions':[],'branch_exclusions':[],
      'mutation_checks_skipped':args.skip_mutations,'mutations':[], 'commands':[],
      'scope_notes':['Complete original MultiComMgr translation unit and real communication collaborators.',
      'Only the proprietary external network ABI is simulated. The original dynamic loader resolves all required symbols.',
      'Original wx pending-event delivery, ownership and Boost threads are exercised.',
      'Only MultiComMgr.cpp is instrumented; other platforms, successful WAN login, non-LAN paths and exception alternatives remain obligations.']}
    spec=importlib.util.spec_from_file_location('manager_original_support',HERE.parent/'ffutils/support.py')
    support=importlib.util.module_from_spec(spec);spec.loader.exec_module(support)
    try:
        if sys.platform!='linux' or not os.environ.get('DISPLAY'):raise RuntimeError('Actual Xvfb/Linux required')
        subprocess.run(['git','diff','--quiet',PIN,'--','src'],cwd=ROOT,check=True)
        result['production_source_modified']=False
        result['checkout_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        result['compiler']=subprocess.check_output(['g++','--version'],text=True).splitlines()[0]
        result['gcov_version']=subprocess.check_output(['gcov','--version'],text=True).splitlines()[0]
        result['production_files_sha256']={str(path.relative_to(ROOT)):digest(path) for path in sorted(SOURCE.glob('*')) if path.is_file()}
        fixture=list(HERE.glob('*.py'))+list(HERE.glob('*.cpp'))+list(HERE.glob('*.hpp'))+[HERE.parent/'ffutils/support.py',HERE.parent/'ffutils/inputs/libslic3r_version.h']
        result['fixture_files_sha256']={str(path.relative_to(ROOT)):digest(path) for path in fixture}
        for path in fixture:
            dest=build/'fixture'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
        version=build/'generated-input/libslic3r/libslic3r_version.h';version.parent.mkdir(parents=True)
        shutil.copyfile(HERE.parent/'ffutils/inputs/libslic3r_version.h',version)
        flags,libraries,env=support.configuration(None,version)
        flags += ['-DBOOST_LOG_DYN_LINK',f'-I{SOURCE}',f'-I{HERE}',f'-I{ROOT / "src/clipper"}',f'-I{ROOT / "deps/GLEW/glew/include"}']
        # The manager uses the genuine application PCH. The other original
        # communication units use the same real prerequisite headers as the
        # accepted command/worker suites, without a replacement application.
        support_flags=['-std=c++17','-O0','-g0','-pthread','-DBOOST_LOG_DYN_LINK',
          '-ffunction-sections','-fdata-sections',f'-I{SOURCE}',f'-I{HERE}',f'-I{ROOT / "src"}',
          *shlex.split(subprocess.check_output(['wx-config','--cxxflags'],text=True)),
          '-include','wx/string.h','-include','wx/event.h','-include','boost/log/trivial.hpp','-include','boost/filesystem.hpp']
        libraries += ['-lboost_log','-lboost_thread','-lboost_chrono','-lboost_filesystem','-lboost_regex','-lboost_atomic','-lboost_date_time','-ltbb','-lcrypto','-ldl']
        instrument=['--coverage','-fprofile-abs-path','-fprofile-update=atomic']
        env['GCOV_ERROR_FILE']=str(build/'gcov-runtime-errors.log');env['GCOV_EXIT_AT_ERROR']='1'
        def command(argv,log,expected=0,timeout=900):
            receipt,output=support.execute(argv,log,env=env,cwd=ROOT,timeout=timeout)
            result['commands'].append(receipt)
            if receipt['returncode']!=expected or receipt['timed_out'] or receipt['interrupted']:
                raise RuntimeError('Unexpected command result: '+str(log))
            return output
        plugin_source=build/'plugin.cpp';result['required_abi_symbols']=generate(SOURCE,plugin_source)
        command(['g++','-std=c++17','-O0','-fPIC','-shared',f'-I{SOURCE}',f'-I{HERE}',str(plugin_source),'-o',str(build/'network-fixture.so')],build/'plugin.compile.log')
        objects=[]
        for name in UNITS:
            obj=build/(name+'.o');measured=name=='MultiComMgr'
            command(['g++',*(flags if measured else support_flags),*(instrument if measured else []),'-MMD','-MF',str(obj.with_suffix('.d')),'-c',str(SOURCE/(name+'.cpp')),'-o',str(obj)],build/(name+'.compile.log'))
            objects.append(obj)
        driver=build/'test_multicom_manager.o'
        command(['g++',*support_flags,'-c',str(HERE/'test_multicom_manager.cpp'),'-o',str(driver)],build/'driver.compile.log')
        binary=build/'test_multicom_manager'
        command(['g++',*instrument,*map(str,objects),str(driver),'-Wl,--gc-sections',*libraries,'-o',str(binary)],build/'link.log')
        output=command([str(binary),str(build/'network-fixture.so'),str(build)],build/'run.log',timeout=60)
        if any(token in output for token in ('WX_ASSERT','UNPLANNED_ABI','HARNESS_ERROR','-CRITICAL','FAIL multicom_manager:')):
            raise RuntimeError('Framework or harness failure in positive run')
        matches=re.findall(r'^PASS multicom_manager cases=(\d+) assertions=(\d+)$',output,re.M)
        if len(matches)!=1:raise RuntimeError('Missing actual completed native census')
        result['cases_passed'],result['assertions_passed']=map(int,matches[0])
        result['case_names']=re.findall(r'^CASE (\w+)$',output,re.M)
        if tuple(result['case_names'])!=EXPECTED_CASES or len(result['case_names'])!=result['cases_passed']:raise RuntimeError('Case census mismatch')
        result['case_assertions']=[{'case':name,'assertions':int(count)} for name,count in re.findall(r'^CASE_ASSERTIONS (\w+) (\d+)$',output,re.M)]
        if [x['case'] for x in result['case_assertions']]!=list(EXPECTED_CASES) or sum(x['assertions'] for x in result['case_assertions'])!=result['assertions_passed']:
            raise RuntimeError('Positive case assertion census mismatch')
        result['binary']=str(binary);result['binary_sha256']=digest(binary)
        command(['gcov','--json-format','--branch-probabilities','--branch-counts',str(build/'MultiComMgr.o')],build/'gcov.log')
        # gcov writes to cwd; move only this exact own generated result.
        gcov=ROOT/'MultiComMgr.gcov.json.gz'
        if not gcov.is_file():raise RuntimeError('Missing actual manager raw gcov output')
        gcov.rename(build/gcov.name)
        with gzip.open(build/gcov.name,'rt') as stream:raw=json.load(stream)
        target=str((SOURCE/'MultiComMgr.cpp').resolve())
        rows=[row for row in raw['files'] if str(Path(row['file']).resolve())==target]
        if len(rows)!=1:raise RuntimeError('Expected one complete original manager raw record')
        row=rows[0]; lines={}
        for entry in row['lines']:
            if entry['count']<0 or any(b['count']<0 for b in entry.get('branches',[])):raise RuntimeError('Negative raw profile counter')
            lines[entry['line_number']]=lines.get(entry['line_number'],0)+entry['count']
        branches=[b for entry in row['lines'] for b in entry.get('branches',[])]
        result['coverage']={str((SOURCE/'MultiComMgr.cpp').relative_to(ROOT)):{
          'physical_lines':len(lines),'covered_physical_lines':sum(x>0 for x in lines.values()),
          'uncovered_physical_lines':[n for n,c in sorted(lines.items()) if c==0],
          'raw_branches':len(branches),'covered_raw_branches':sum(b['count']>0 for b in branches),
          'uncovered_throw_branches':sum(b['count']==0 and b.get('throw',False) for b in branches),
          'uncovered_branch_records':[dict(b,line=entry['line_number'],function=entry.get('function_name')) for entry in row['lines'] for b in entry.get('branches',[]) if b['count']==0],
          'emitted_functions':len(row['functions']),'executed_functions':sum(f['execution_count']>0 for f in row['functions']),
          'function_records':row['functions'],'branch_exclusions':[],'source_inventory_available':False}}
        result['raw_coverage_artifacts_sha256']={p.name:digest(p) for p in build.iterdir() if p.name.endswith(('.gcno','.gcda','.gcov.json.gz'))}
        positive={p.name:digest(p) for p in build.iterdir() if p.is_file()}
        if not args.skip_mutations:
            original=(SOURCE/'MultiComMgr.cpp').read_text()
            for (name,before,after,assertion),prefix_length in zip(VARIANTS,CONTROL_PREFIX):
                if original.count(before)!=1:raise RuntimeError('Nonunique mutation '+name)
                folder=build/'mutants'/name;folder.mkdir(parents=True)
                changed=folder/'MultiComMgr.cpp';changed.write_text(original.replace(before,after))
                obj=folder/'MultiComMgr.o';exe=folder/'test_multicom_manager'
                command(['g++',*flags,'-c',str(changed),'-o',str(obj)],folder/'compile.log')
                command(['g++',str(obj),*[str(x) for x in objects if x.stem!='MultiComMgr'],str(driver),'-Wl,--gc-sections',*libraries,'-o',str(exe)],folder/'link.log')
                rejected=command([str(exe),str(build/'network-fixture.so'),str(folder)],folder/'run.log',expected=1,timeout=60)
                failures=re.findall(r'^FAIL multicom_manager: \d+: (.+)$',rejected,re.M)
                if failures!=[assertion] or any(x in rejected for x in ('WX_ASSERT','UNPLANNED_ABI','HARNESS_ERROR','-CRITICAL','PASS multicom_manager')):
                    raise RuntimeError('Control did not fail its exact assertion: '+name)
                cases=re.findall(r'^CASE (\w+)$',rejected,re.M)
                case_assertions=[{'case':label,'assertions':int(count)} for label,count in re.findall(r'^CASE_ASSERTIONS (\w+) (\d+)$',rejected,re.M)]
                rejection_census=re.findall(r'^REJECT_CENSUS cases=(\d+) assertions=(\d+)$',rejected,re.M)
                if cases!=list(EXPECTED_CASES[:prefix_length]) or case_assertions!=result['case_assertions'][:prefix_length] or len(rejection_census)!=1 or int(rejection_census[0][0])!=prefix_length:
                    raise RuntimeError('Control failed at an unexpected case prefix: '+name)
                result['mutations'].append({'name':name,'status':'rejected','expected_assertion':assertion,'reason':failures[0],'instrumented':False,
                 'verified_case_prefix':cases,'rejection_case_count':prefix_length,'rejection_assertion_count':int(rejection_census[0][1]),
                 'run_log':str(folder/'run.log'),'binary_sha256':digest(exe),'source_sha256':digest(changed)})
            for relative,h in positive.items():
                if digest(build/relative)!=h:raise RuntimeError('Control changed original positive evidence: '+relative)
        result['verification_complete']=not args.skip_mutations
        result['status']='passed'
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:
        result['error']=str(error)
    # Even a failed or interrupted attempt retains the final source-identity
    # observation. No mutation or mid-run edit can silently change the baseline.
    drift=[]
    for key in ('production_files_sha256','fixture_files_sha256'):
        for relative,expected in result.get(key,{}).items():
            path=ROOT/relative
            if not path.is_file() or digest(path)!=expected:drift.append(relative)
    result['final_source_fixture_drift']=drift
    if drift:result.update(status='failed',verification_complete=False,error='Source/fixture drift during execution')
    result['artifact_sha256']={str(p.relative_to(build)):digest(p) for p in build.rglob('*') if p.is_file() and p.name!='results.json'}
    (build/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    brief={key:result.get(key) for key in ('suite','status','cases_passed','assertions_passed','error')}
    brief['mutants_rejected']=len(result['mutations'])
    if 'coverage' in result:brief['coverage']={path:{k:v for k,v in data.items() if k not in {'function_records','uncovered_branch_records','uncovered_physical_lines'}} for path,data in result['coverage'].items()}
    print(json.dumps(brief,indent=2));return int(result['status']!='passed')

if __name__=='__main__':raise SystemExit(main())
