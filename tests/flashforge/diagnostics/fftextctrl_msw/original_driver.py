from pathlib import Path
import hashlib,json,os,re,shlex,shutil,subprocess,time

ROOT=Path('/content/orca-textctrl-msw-e178')
OLD=ROOT/'fixture-build-004'
REPO=Path('/content/orca-flashforge-e178/Orca-Flashforge')
OUT=ROOT/'fixture-run-011';OUT.mkdir(exist_ok=False)
PIN='c45cc8216c184574c36873314ae7caea67c7a1ad'
steps=[]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(argv,name,cwd=OUT,env=None,timeout=600,check=True):
    argv=[str(x) for x in argv];t=time.time()
    with (OUT/(name+'.log')).open('wb') as log:
        p=subprocess.run(argv,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
    steps.append({'argv':argv,'cwd':str(cwd),'returncode':p.returncode,'seconds':time.time()-t,'log':str(OUT/(name+'.log'))})
    (OUT/'steps.json').write_text(json.dumps(steps,indent=2))
    if check and p.returncode:raise RuntimeError(name+' failed')
    return p
try:
    depfile=ROOT/'windows-dependencies-005/RESULT.json'
    deadline=time.monotonic()+7200
    while True:
        try: dependencies=json.loads(depfile.read_text())
        except (FileNotFoundError,json.JSONDecodeError): dependencies=None
        if dependencies:break
        if time.monotonic()>deadline:raise RuntimeError('Dependency completion was not observed')
        time.sleep(5)
    assert dependencies['status']=='passed',str(dependencies.get('error','dependency failure'))[:400]
    run(['git','diff','--exit-code',PIN,'--','src'],'source-before',cwd=REPO)
    assert not list(OLD.glob('*.gcda')),'An earlier native profile exists'
    originals=json.loads((OLD/'source-hashes.json').read_text())
    assert all(sha(REPO/name)==value for name,value in originals.items())
    inputs=json.loads((OLD/'compiler-inputs.json').read_text())
    assert all(sha(path)==record['sha256'] for path,record in inputs.items())
    command=next(x['argv'] for x in json.loads((OLD/'steps.json').read_text()) if x['log'].endswith('/FFTextCtrl-compile.log'))
    cxx=command[0];flags=[x for x in command[1:command.index('-MD')] if x not in {'--coverage','-fprofile-abs-path'}]
    prior=ROOT/'fixture-run-008'
    fixture=ROOT/'msw_textctrl_002.cpp';fixture_object=OUT/'msw_textctrl.o'
    utils=REPO/'src/libslic3r/utils.cpp';utility=OUT/'utils.o'
    assert subprocess.check_output(['git','show',PIN+':src/libslic3r/utils.cpp'],cwd=REPO)==utils.read_bytes()
    reused={}
    for name in ['msw_textctrl.o','msw_textctrl.d']:
        src=prior/name;dst=OUT/name
        assert src.exists();shutil.copyfile(src,dst)
        reused[name]={'origin':str(src),'sha256':sha(src),'copy_sha256':sha(dst)}
        assert sha(src)==sha(dst)
    (OUT/'reused-object-provenance.json').write_text(json.dumps(reused,indent=2))
    boost=ROOT/'windows-dependencies/boost_1_83_0'
    utility_flags=[x for x in flags if x!='-DSLIC3R_CURRENTLY_COMPILING_GUI_MODULE']
    utility_flags=[str(REPO/'src/libslic3r/pchheader.hpp') if x==str(REPO/'src/slic3r/pchheader.hpp') else x for x in utility_flags]
    utility_flags.insert(utility_flags.index('-I'+str(ROOT/'cross-headers')),'-I'+str(boost))
    run([cxx,*utility_flags,'-MD','-MF',utility.with_suffix('.d'),'-c',utils,'-o',utility],'utils-upstream-compile')
    inputs={}
    depfiles=[OLD/(name+'.d') for name in ['FFTextCtrl','Label','StaticBox','StateHandler','StateColor']]+[fixture_object.with_suffix('.d'),utility.with_suffix('.d')]
    for depfile in depfiles:
        for token in shlex.split(depfile.read_text().replace('\\\n',' ').partition(':')[2]):
            path=Path(token).resolve();inputs[str(path)]={'sha256':sha(path),'bytes':path.stat().st_size}
            if path.is_relative_to(REPO/'src'):
                assert subprocess.check_output(['git','show',PIN+':'+str(path.relative_to(REPO))],cwd=REPO)==path.read_bytes()
    compared=[];differences=[]
    for name,record in inputs.items():
        path=Path(name)
        for prefix,upstream in [(Path('/usr/include/boost'),boost/'boost'),(Path('/usr/include/oneapi/tbb'),ROOT/'windows-dependencies/oneTBB-2021.11.0/include/oneapi/tbb')]:
            if path.is_relative_to(prefix):
                original=upstream/path.relative_to(prefix)
                row={'compiler_input':name,'upstream':str(original),'input_sha256':sha(path),'upstream_sha256':sha(original)}
                compared.append(row)
                if row['input_sha256']!=row['upstream_sha256']:differences.append(row)
    (OUT/'dependency-headers.json').write_text(json.dumps({'matched':len(compared),'differences':differences,'records':compared,'utils_boost_headers':str(boost/'boost')},indent=2))
    assert not differences,'Compiler dependency header mismatch'
    (OUT/'compiler-inputs.json').write_text(json.dumps(inputs,sort_keys=True,indent=2))
    wxlibs=shlex.split(subprocess.check_output([ROOT/'wxbuild/wx-config','--libs','base,core'],text=True))
    boostlibs=sorted((ROOT/'windows-dependencies/boost_1_83_0/stage/lib').glob('*.a'))
    tbbimports=sorted((ROOT/'windows-dependencies-002/tbb-build').rglob('*tbb*.dll.a'))
    assert boostlibs and tbbimports
    cryptolib=ROOT/'openssl-3.0.13/libcrypto.a'
    assert cryptolib.is_file()
    dlls=sorted((ROOT/'windows-dependencies-002/tbb-build').rglob('*.dll'))
    for name in ['libstdc++-6.dll','libgcc_s_seh-1.dll','libwinpthread-1.dll']:
        path=Path(subprocess.check_output([cxx,'-print-file-name='+name],text=True).strip())
        assert path.is_file(),name
        dlls.append(path)
    for path in dlls:shutil.copyfile(path,OUT/path.name)
    objects=[OLD/(name+'.o') for name in ['FFTextCtrl','Label','StaticBox','StateHandler','StateColor']]+[fixture_object,utility]
    binary=OUT/'msw_textctrl.exe'
    link=[cxx,*flags,'--coverage',*objects,'-Wl,--gc-sections','-Wl,--print-gc-sections','-Wl,--trace','-static','-static-libgcc','-static-libstdc++','-Wl,--start-group',*boostlibs,*tbbimports,cryptolib,'-Wl,--end-group',*wxlibs,'-lpsapi','-lbcrypt','-lcrypt32','-lws2_32','-o',binary]
    run(link,'native-link')
    run(['x86_64-w64-mingw32-objdump','-p',binary],'binary-imports')
    wine_wrapper=OUT/'wine_owned.py'
    wine_wrapper.write_text("import os,subprocess,sys\nassert os.environ.get('WINEPREFIX')=='/content/orca-textctrl-msw-e178/wineprefix'\np=subprocess.run(['wine',sys.argv[1]])\nprint('WINE_PROCESS_EXIT',p.returncode,flush=True)\nsubprocess.run(['wineserver','-k'],check=True)\nsys.exit(p.returncode)\n")
    env={**os.environ,'WINEPREFIX':str(ROOT/'wineprefix'),'WINEARCH':'win64','WINEDEBUG':'-all'}
    native=run(['xvfb-run','-a','-s','-screen 0 1280x1024x24','python3',wine_wrapper,binary],'native-run',env=env,timeout=180,check=False)
    for name in ['FFTextCtrl','Label','StaticBox','StateHandler','StateColor']:
        profile=OLD/(name+'.gcda')
        if profile.exists():run(['x86_64-w64-mingw32-gcov','--json-format','-b','-c',profile],name+'-gcov',check=False)
    run(['git','diff','--exit-code',PIN,'--','src'],'source-after',cwd=REPO)
    assert all(sha(path)==record['sha256'] for path,record in inputs.items())
    output=(OUT/'native-run.log').read_text(errors='replace')
    expected_cases=['constructor_and_public_limit','edits_and_rollback','silent_change_history_and_lower_limit','unicode_counter_units','foreign_text_event','real_clipboard_capacity_and_insertion','paste_foreign_and_nontext_clipboard','native_empty_and_nonempty_paint','native_owner_cleanup']
    expected_counts=[10,15,22,25,27,35,39,61,62]
    actual_cases=re.findall(r'^CASE_PASS ([a-z_]+) assertions=(\d+)\s*$',output,re.M)
    case_census=[(name,int(count)) for name,count in actual_cases]==list(zip(expected_cases,expected_counts))
    terminal=re.findall(r'^COMPLETE cases=(\d+) assertions=(\d+) source_unmodified=1\s*$',output,re.M)
    accepted=native.returncode==0 and case_census and terminal==[('9','62')] and 'FAIL ' not in output and 'WX_ASSERT' not in output
    result={'status':'passed' if accepted else 'failed','exact_case_census':case_census,'expected_case_assertions':list(zip(expected_cases,expected_counts)),'actual_case_assertions':actual_cases,'complete_records':terminal,'native_exit':native.returncode,'binary':str(binary),'binary_sha256':sha(binary),'fixture_sha256':sha(fixture),'compiled_fixture_object':str(fixture_object),'compiled_fixture_object_sha256':sha(fixture_object),'compile_build':str(OLD),'source_commit':PIN,'source_hashes':originals,'support_source_sha256':{'src/libslic3r/utils.cpp':sha(utils)},'production_source_modified':False,'backend':'genuine wxMSW 3.2.4 / Wine 9.0 / Linux x86_64, not a native Windows OS','coverage_credit':False,'dependency_result_sha256':sha(depfile),'link_libraries':[str(p) for p in boostlibs+tbbimports+[cryptolib]],'dlls':[{'path':str(OUT/p.name),'sha256':sha(OUT/p.name)} for p in dlls],'steps':steps}
except BaseException as exc:
    result={'status':'failed','error_type':type(exc).__name__,'error':str(exc),'steps':steps,'coverage_credit':False}
    (OUT/'RESULT.json').write_text(json.dumps(result,indent=2));raise
(OUT/'RESULT.json').write_text(json.dumps(result,indent=2))
print(json.dumps({'status':result['status'],'native_exit':result['native_exit'],'binary_sha256':result['binary_sha256']}))
