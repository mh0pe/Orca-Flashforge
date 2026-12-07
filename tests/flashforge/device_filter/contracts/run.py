#!/usr/bin/env python3
"""Future standard-kernel/TurboLean checks and 21 exact bound native comparisons.

This runner must be executed after a complete fresh native device-filter pass.
Its presence or source-only checks confer no formal or native coverage credit.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
sys.dont_write_bytecode=True

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
DECLARATIONS=["identical_press_has_no_event","outside_has_no_event","pressing_has_no_release_event",
    "inside_release_emits_once","pressed_color_has_priority","hover_color_has_priority",
    "empty_layout_retains_border","layout_height_counts_rows"]
PIN="c45cc8216c184574c36873314ae7caea67c7a1ad"


def digest(path):
    with Path(path).open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()


def require(value,message):
    if not value: raise RuntimeError(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive-run',type=Path,required=True)
    parser.add_argument('--build-dir',type=Path,required=True)
    parser.add_argument('--turbo-lean',type=Path,required=True)
    parser.add_argument('--turbo-source',type=Path,required=True)
    parser.add_argument('--lean',default='lean')
    parser.add_argument('--lake',default='lake')
    args=parser.parse_args()
    native,build=args.positive_run.resolve(),args.build_dir.resolve()
    report=native/'results.json'; positive=json.loads(report.read_text())
    require(positive.get('suite')=='device_filter' and positive.get('status')=='passed'
        and positive.get('verification_complete') is True and positive.get('selected_profile_complete') is True,
        'The full exact positive and control profile must pass before formal comparison')
    require(positive.get('cases_passed')==10 and positive.get('assertions_passed')==245 and positive.get('mutants_rejected')==20,
        'Unexpected native case/assertion/control census')
    require(positive.get('source_commit')==PIN,'Wrong original production pin')
    require(digest(native/'test_device_filter')==positive['binary_sha256'],'Positive native binary changed')
    require(not build.exists(),'Use a new absent formal evidence directory')
    native_observations=native/'native-observations.json'
    require(digest(native_observations)==positive['native_observations']['sha256']
        ==positive['artifact_sha256']['native-observations.json'],'Native observation identity changed')
    require(digest(native/'run.log')==positive['artifact_sha256']['run.log'],'Positive native transcript changed')
    sys.path.insert(0,str(HERE.parent))
    from observations import parse_observations
    observed=json.loads(native_observations.read_text())
    require(observed==parse_observations((native/'run.log').read_text()),'Native observation reader differs from the actual transcript')
    for name,expected in positive['test_sha256'].items():
        require(digest(ROOT/name)==expected,'Native fixture input changed: '+name)
    for name,expected in positive['source_sha256'].items():
        require(digest(ROOT/name)==expected,'Original production source changed: '+name)
    subprocess.run(['git','diff','--quiet',PIN,'--','src'],cwd=ROOT,check=True)
    pin=json.loads((HERE/'TOOLCHAIN_PIN.json').read_text())
    expected=pin['turbo_lean_commit']
    require(expected=='cf2b536909b0c2ef1ee006dcea66e55e3e287d3a','Unexpected TurboLean pin')
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=args.turbo_source,text=True).strip()
    require(actual==expected,'Actual TurboLean checkout differs')
    require(not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=args.turbo_source).strip(),
        'Actual TurboLean tracked source is modified')
    lean=Path(shutil.which(args.lean) or args.lean).resolve(); lake=Path(shutil.which(args.lake) or args.lake).resolve()
    version=subprocess.check_output([lean,'--version'],text=True).strip()
    require('version 4.35.0,' in version,'Lean differs from the exact toolchain pin')
    build.mkdir(parents=True); project=build/'project'; project.mkdir()
    proof_files=[HERE/'DeviceFilterContracts.lean',HERE/'Oracle.lean',HERE/'lakefile.toml',HERE/'lean-toolchain',
        HERE/'TOOLCHAIN_PIN.json',Path(__file__),HERE.parent/'observations.py']
    for source in proof_files: shutil.copyfile(source,project/source.name)
    proof_hashes={str(source.relative_to(ROOT)):digest(source) for source in proof_files}
    env=dict(os.environ,TURBO_LEAN_HOME=str(build/'turbo-cas'),DO_NOT_TRACK='1')
    result={'schema_version':1,'suite':'device_filter_contracts','status':'running','source_commit':PIN,
        'native_report':str(report),'native_report_sha256':digest(report),'native_binary_sha256':positive['binary_sha256'],
        'native_test_sha256':positive['test_sha256']['tests/flashforge/device_filter/test_device_filter.cpp'],
        'native_observations':{'path':str(native_observations),'sha256':digest(native_observations)},
        'source_sha256':positive['source_sha256'],'fixture_files_sha256':proof_hashes,
        'turbo_lean_commit':actual,'turbo_lean_binary_sha256':digest(args.turbo_lean),'lean_version':version,
        'lean_binary_sha256':digest(lean),'lake_binary_sha256':digest(lake),'kernel_engine':'standard',
        'steps':[],'theorems':[],'native_comparisons':[],'coverage_credit':False,
        'universal_cpp_refinement_proved':False,'whole_custom_scope_coverage_claimed':False,
        'scope':'Eight independent Lean laws and 21 finite original-native transition/color/layout rows. Native font metrics are inputs, not a proof of wx rendering.'}

    def save(): (build/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n')
    def run(name,command,timeout=300):
        started=time.monotonic()
        completed=subprocess.run(list(map(str,command)),cwd=project,env=env,capture_output=True,text=True,timeout=timeout)
        out,err=build/(name+'.stdout'),build/(name+'.stderr')
        out.write_text(completed.stdout); err.write_text(completed.stderr)
        result['steps'].append({'name':name,'command':list(map(str,command)),'exit_code':completed.returncode,
            'seconds':round(time.monotonic()-started,3),'stdout':str(out),'stdout_sha256':digest(out),'stderr':str(err),'stderr_sha256':digest(err)})
        save(); return completed

    try:
        require(run('lake-build',[lake,'build','DeviceFilterContracts']).returncode==0,'The independent model did not compile')
        audit=run('axiom-audit',[lake,'env',lean,'DeviceFilterContracts.lean'])
        require(audit.returncode==0,'The fresh standard-kernel axiom audit did not compile')
        audited={}
        for line in audit.stdout.splitlines():
            match=re.fullmatch(r"'DeviceFilterContracts\.([A-Za-z_]+)' (?:does not depend on any axioms|depends on axioms: \[(.*)\])",line.strip())
            if match:
                require(match.group(1) not in audited,'Duplicate axiom declaration')
                axioms=[name.strip() for name in (match.group(2) or '').split(',') if name.strip()]
                require(set(axioms).issubset({'propext','Classical.choice','Quot.sound'}),'Unexpected axiom or sorryAx')
                audited[match.group(1)]=axioms
        require(set(audited)==set(DECLARATIONS),'Fresh audit omits or adds model declarations')
        result['axiom_audit']={'sorry_absent':True,'allowed_axioms':['propext','Classical.choice','Quot.sound'],'declarations':audited}
        for name in DECLARATIONS:
            declaration='DeviceFilterContracts.'+name
            checked=run(name,[args.turbo_lean.resolve(),'--json','--no-daemon','check','DeviceFilterContracts.lean',
                '--decl',declaration,'--project-dir',project,'--kernel','standard','--timeout','180'])
            require(checked.returncode==0,'TurboLean failed: '+declaration)
            item=json.loads(checked.stdout)
            require(item.get('status')=='theorem_verified' and item.get('decl')==declaration and item.get('kernel_engine')=='standard',
                'TurboLean did not verify this exact declaration with the standard kernel')
            require(not item.get('allow_sorry',False) and item.get('used_sorry',False) is False and item.get('sorry_count',0)==0,
                'Unexpected permissive sorry admission')
            result['theorems'].append(item); save()
        inputs=observed['oracle_arguments']
        argv=[str(inputs[name]) for name in ('row_height','narrow_width','wide_width')]
        oracle=run('lean-oracle',[lake,'env',lean,'--run','Oracle.lean',*argv])
        require(oracle.returncode==0,'Independent executable Lean oracle failed')
        expected_rows=json.loads(oracle.stdout)
        require(len(expected_rows)==21 and expected_rows==observed['rows'],'Actual native observations differ from the independent Lean model')
        result['native_comparisons']=[{'index':i,'kind':row['kind'],'matches':True} for i,row in enumerate(expected_rows)]
        result['differential']={'kind':'original-native-device-filter-public-observations-v1','comparisons':21,'mismatches':0,
            'press_rows':8,'color_rows':8,'layout_rows':5,'lean_stdout_sha256':digest(build/'lean-oracle.stdout'),
            'native_observations_sha256':digest(native_observations),'actual_native_layout_arguments':inputs}
        false=project/'FalseRelease.lean'
        false.write_text('import DeviceFilterContracts\nexample : DeviceFilterContracts.emitted true false true = 0 := by decide\n')
        rejected=run('false-release-control',[lake,'env',lean,false])
        diagnostic=rejected.stdout+rejected.stderr
        require(rejected.returncode!=0 and 'false' in diagnostic.lower() and 'emitted' in diagnostic,'The exact false release claim was not rejected semantically')
        result['false_theorem_rejected']=True
        negative=build/'sorry-project'; negative.mkdir()
        (negative/'lakefile.toml').write_text('name = "device-filter-sorry-control"\nversion = "0.1.0"\n[[lean_lib]]\nname = "SorryControl"\n')
        (negative/'lean-toolchain').write_text((HERE/'lean-toolchain').read_text())
        source=negative/'SorryControl.lean'; source.write_text('import Std\ntheorem DeviceFilterDeliberateSorry : False := by sorry\n')
        rejected=run('sorry-control',[args.turbo_lean.resolve(),'--json','--no-daemon','check',source,'--decl','DeviceFilterDeliberateSorry',
            '--project-dir',negative,'--kernel','standard','--timeout','180'])
        diagnostic=rejected.stdout+rejected.stderr
        require(rejected.returncode!=0 and 'Soundness hygiene violation' in diagnostic and 'sorry' in diagnostic.lower(),
            'TurboLean did not reject the deliberate sorry for its precise hygiene reason')
        result['deliberate_sorry_rejected']=True; result['sorry_control_rejected']=True
        for name,expected in proof_hashes.items(): require(digest(ROOT/name)==expected,'Proof source changed during verification')
        require(digest(report)==result['native_report_sha256'] and digest(native_observations)==result['native_observations']['sha256'],
            'Bound native observations changed during formal verification')
        result['status']='passed'
    except (RuntimeError,OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        result['status']='failed'; result['error']=str(error)
    result['artifact_sha256']={str(path.relative_to(build)):digest(path) for path in sorted(build.rglob('*')) if path.is_file() and path.name!='RESULT.json'}
    save()
    print(json.dumps({name:result.get(name) for name in ('suite','status','error')},indent=2))
    return int(result['status']!='passed')


if __name__=='__main__': raise SystemExit(main())
