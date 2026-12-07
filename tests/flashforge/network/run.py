#!/usr/bin/env python3
"""Fresh real-loader tests of the frozen source, reconstructed after reset."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
sys.path.insert(0, str(HERE.parent))
import native_support as support


def generate(build):
    source = (SOURCE / "FlashNetworkIntfc.cpp").read_text()
    bindings = re.findall(r"^\s*INIT_FUNC_PTR\((\w+), (fnet_\w+)\);", source, re.M)
    declared = re.findall(r"decltype\(&(fnet_\w+)\)\s+(\w+)\s*;", (SOURCE / "FlashNetworkIntfc.h").read_text())
    if set(bindings) != {(field, name) for name, field in declared} or len(bindings) != len(declared):
        raise RuntimeError("Loader and public ABI inventories disagree")
    header = (SOURCE / "FlashNetwork.h").read_text()
    prototypes = {match.group(2): match.group(1).strip() + " " + match.group(2) + match.group(3)
                  for match in re.finditer(r"^FNET_API\s+(.+?)\s+(fnet_\w+)(\([^;]*?\));", header, re.M)}
    # Pointer-return signatures have no whitespace between '*' and the function.
    for match in re.finditer(r"^FNET_API\s+(.+?\*)\s*(fnet_\w+)(\([^;]*?\));", header, re.M):
        prototypes[match.group(2)] = match.group(1).strip() + " " + match.group(2) + match.group(3)
    controls = '''#include "fixture.hpp"
static PluginState state{};
static int init_result = FNET_OK;
static const char *version_value = "3.0.0";
extern "C" void fixture_reset(int value, const char *version) { state = {}; init_result=value; version_value=version; }
extern "C" const PluginState *fixture_state() { return &state; }
'''
    special = {
        "fnet_initlize": "{ ++state.init_calls; state.server=serverSettingsPath; state.settings=logSettings; state.directory=logSettings->fileDir; state.hours=logSettings->expireHours; state.level=logSettings->level; return init_result; }",
        "fnet_uninitlize": "{ ++state.uninit_calls; }",
        "fnet_getVersion": "{ ++state.version_calls; return version_value; }",
    }
    for index, (_, name) in enumerate(bindings):
        if name not in prototypes: raise RuntimeError("Missing actual ABI declaration: " + name)
        prototype = prototypes[name]
        body = special.get(name, "{}" if prototype.startswith("void ") and not prototype.startswith("void *") else "{ return {}; }")
        controls += f'\n#if OMIT_SYMBOL != {index}\nextern "C" {prototype} {body}\n#endif\n'
    (build / "plugin.cpp").write_text(controls)
    (build / "bindings.inc").write_text("\n".join(
        '{"' + name + '", [](const fnet::FlashNetworkIntfc &target) { return reinterpret_cast<void *>(target.' + field + '); }},'
        for field, name in bindings) + "\n")
    (build / "source-obligations.json").write_text(json.dumps({"scope":"Every original required Linux loader symbol", "source_sha256":support.digest(SOURCE/'FlashNetworkIntfc.cpp'), "symbols":[{"field":f,"symbol":n} for f,n in bindings]},indent=2)+"\n")
    return bindings


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir',type=Path,default=ROOT/'build/flashforge-network')
    parser.add_argument('--cxx',default='g++'); parser.add_argument('--gcov',default='gcov')
    parser.add_argument('--coverage',choices=('gcov','none'),default='gcov')
    parser.add_argument('--skip-mutations',action='store_true')
    args=parser.parse_args(); build=args.build_dir.resolve(); build.mkdir(parents=True,exist_ok=True)
    if sys.platform!='linux':parser.error('This recovered real-loader profile supports Linux only')
    result={'schema_version':1,'status':'failed','platform':sys.platform,'source_commit':support.BASELINE['fork_commit'],
            'checkout_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'reconstructed_after_reset':True,'historical_execution_reused':False,'coverage_exclusions':[],
            'eligible_for_rebase':False,'complete_source_inventory':False,'mutations':[]}
    try:
        result['source_sha256']=support.bind_source([SOURCE/name for name in ('FlashNetworkIntfc.cpp','FlashNetworkIntfc.h','FlashNetwork.h')])
        result['fixture_sha256']={str(path.relative_to(ROOT)):support.digest(path) for path in [HERE/'run.py',HERE/'test_network.cpp',HERE/'fixture.hpp',HERE.parent/'native_support.py']}
        bindings=generate(build); result['required_symbols']=len(bindings)
        includes=[f'-I{SOURCE}',f'-I{HERE}',f'-I{build}','-include','cstring','-include','cstdio']
        for index in [-1,*range(len(bindings))]:
            destination=build/('complete.so' if index==-1 else f'missing-{index}.so')
            support.run([args.cxx,'-std=c++17','-O0','-fPIC','-shared',*includes,f'-DOMIT_SYMBOL={index}',str(build/'plugin.cpp'),'-o',str(destination)],build/f'plugin-{index}.log',timeout=60)
        shutil.copyfile(build/'complete.so',build/'network-é.so')
        (build/'invalid-library.so').write_text('This is intentionally not an ELF shared object.\n')
        for profile in build.glob('*.gcda'):profile.unlink()
        instrument=['--coverage','-fprofile-abs-path','-fprofile-update=atomic'] if args.coverage=='gcov' else []
        target=build/'FlashNetworkIntfc.o'; driver=build/'test_network.o'; binary=build/'test_network'
        support.run([args.cxx,'-std=c++17','-O0',*includes,*instrument,'-c',str(SOURCE/'FlashNetworkIntfc.cpp'),'-o',str(target)],build/'compile-target.log')
        support.run([args.cxx,'-std=c++17','-O0',*includes,'-c',str(HERE/'test_network.cpp'),'-o',str(driver)],build/'compile-driver.log')
        support.run([args.cxx,*instrument,str(target),str(driver),'-ldl','-o',str(binary)],build/'link.log')
        output=support.run([str(binary),str(build)],build/'run.log',timeout=60)
        match=re.search(r'PASS network cases=(\d+) assertions=(\d+) symbols=(\d+)',output)
        if match is None:raise RuntimeError('Missing successful real test summary')
        result.update({'cases_passed':int(match[1]),'assertions_passed':int(match[2]),'binary':str(binary.relative_to(ROOT)) if binary.is_relative_to(ROOT) else str(binary),'binary_sha256':support.digest(binary)})
        if args.coverage=='gcov':
            result['coverage']=support.collect(build,[target],[SOURCE/'FlashNetworkIntfc.cpp'],args.gcov)
            result['raw_coverage_artifacts_sha256']=result['coverage']['raw_artifacts']
        if not args.skip_mutations:
            original=(SOURCE/'FlashNetworkIntfc.cpp').read_text()
            variants=[('accept_wrong_version','strcmp(getVersion(), "3.0.0") == 0','strcmp(getVersion(), "3.0.0") != 0'),
                      ('omit_required_lan_symbol','    INIT_FUNC_PTR(getLanDevList, fnet_getLanDevList);','    // deliberately omit one required symbol'),
                      ('lose_shutdown','        uninitlize();','        /* deliberately omit shutdown */'),
                      ('lose_server_settings','initlize(serverSettingsPath, &logSettings)','initlize(nullptr, &logSettings)')]
            for name,old,new in variants:
                if original.count(old)!=1:raise RuntimeError('Mutation anchor is not unique: '+name)
                path=build/(name+'.cpp'); path.write_text(original.replace(old,new))
                exe=build/name
                support.run([args.cxx,'-std=c++17','-O0',*includes,str(path),str(driver),'-ldl','-o',str(exe)],build/(name+'-compile.log'))
                text=support.run([str(exe),str(build)],build/(name+'-run.log'),timeout=60,expected_code=1)
                if 'FAIL network:' not in text:raise RuntimeError('Mutation did not fail an actual assertion: '+name)
                result['mutations'].append({'name':name,'rejected_by_assertion':True,'source_sha256':support.digest(path),'log_sha256':support.digest(build/(name+'-run.log'))})
        for relative,expected in result.get('raw_coverage_artifacts_sha256',{}).items():
            if support.digest(build/relative)!=expected:raise RuntimeError('Mutants changed original compiler profiles: '+relative)
        result['artifact_sha256']={**result.get('raw_coverage_artifacts_sha256',{}),binary.name:support.digest(binary),
            **{path.name:support.digest(path) for path in build.iterdir() if path.suffix in ('.so','.log') or path.name in ('plugin.cpp','bindings.inc','source-obligations.json')}}
        result['status']='passed'
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:result['error']=str(error)
    (build/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:result[key] for key in ('status','cases_passed','assertions_passed','error') if key in result},indent=2))
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
