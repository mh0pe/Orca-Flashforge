from pathlib import Path
import concurrent.futures,difflib,hashlib,json,os,re,shlex,shutil,subprocess,threading,time
ROOT=Path('/content/orca-textctrl-msw-e178')
REPO=Path('/content/orca-flashforge-e178/Orca-Flashforge')
OLD=ROOT/'fixture-build-004';POS=ROOT/'fixture-run-011'
OUT=ROOT/'format-repair-012';OUT.mkdir(exist_ok=False)
PIN='c45cc8216c184574c36873314ae7caea67c7a1ad'
steps=[];lock=threading.Lock()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def snapshot():return {str(p):sha(p) for p in OLD.iterdir() if p.suffix in {'.gcda','.gcno','.o'}}
def run(argv,name,cwd=OUT,env=None,timeout=600,check=True):
    argv=[str(x) for x in argv];t=time.time()
    with (OUT/(name+'.log')).open('wb') as log:
        proc=subprocess.run(argv,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
    row={'argv':argv,'cwd':str(cwd),'returncode':proc.returncode,'seconds':time.time()-t,'log':str(OUT/(name+'.log'))}
    with lock:
        steps.append(row);(OUT/'steps.json').write_text(json.dumps(steps,indent=2))
    if check and proc.returncode:raise RuntimeError(name+' failed')
    return proc
before=snapshot();(OUT/'original-profiles-before.json').write_text(json.dumps(before,sort_keys=True,indent=2))
assert sum(p.endswith('.gcda') for p in before)==5
positive=json.loads((POS/'RESULT.json').read_text())
assert positive['native_exit']==86 and not positive['exact_case_census']
try:
    run(['git','diff','--exit-code',PIN,'--','src'],'source-before',cwd=REPO)
    source_path=REPO/'src/slic3r/GUI/FlashForge/FFTextCtrl.cpp'
    original=source_path.read_bytes();text=original.decode('utf-8')
    assert text.count('wxT("%d/%d")')==2
    repaired=text.replace('wxT("%d/%d")','wxT("%zu/%d")')
    source=OUT/'FFTextCtrl.cpp';source.write_bytes(repaired.encode('utf-8'))
    patch=''.join(difflib.unified_diff(text.splitlines(True),repaired.splitlines(True),fromfile='a/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp',tofile='b/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp'))
    (OUT/'candidate.patch').write_text(patch)
    command=next(x['argv'] for x in json.loads((OLD/'steps.json').read_text()) if x['log'].endswith('/FFTextCtrl-compile.log'))
    cxx=command[0];flags=command[1:command.index('-MD')]
    flags+=['-I'+str(REPO/'src/slic3r/GUI/FlashForge')]
    units={'FFTextCtrl':source,**{name:REPO/('src/slic3r/GUI/Widgets/'+name+'.cpp') for name in ['Label','StaticBox','StateHandler','StateColor']}}
    def compile_unit(item):
        name,path=item;obj=OUT/(name+'.o')
        run([cxx,*flags,'-MD','-MF',obj.with_suffix('.d'),'-c',path,'-o',obj],name+'-compile')
        return obj
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:objects=list(pool.map(compile_unit,units.items()))
    inputs={}
    for depfile in OUT.glob('*.d'):
        for token in shlex.split(depfile.read_text().replace('\\\n',' ').partition(':')[2]):
            path=Path(token).resolve();inputs[str(path)]={'sha256':sha(path),'bytes':path.stat().st_size}
    for name,record in inputs.items():
        path=Path(name)
        if path.is_relative_to(REPO/'src'):
            assert subprocess.check_output(['git','show',PIN+':'+str(path.relative_to(REPO))],cwd=REPO)==path.read_bytes()
    (OUT/'compiler-inputs.json').write_text(json.dumps(inputs,sort_keys=True,indent=2))
    old_link=next(x['argv'] for x in positive['steps'] if x['log'].endswith('/native-link.log'))
    mapping={str(OLD/(name+'.o')):str(OUT/(name+'.o')) for name in units}
    binary=OUT/'format_repair.exe';mapping[positive['binary']]=str(binary)
    link=[mapping.get(x,x) for x in old_link]
    (OUT/'link-identity.json').write_text(json.dumps({'original':old_link,'variant':link,'only_replacements':mapping,'same_fixture_object':positive['compiled_fixture_object'],'same_fixture_object_sha256':positive['compiled_fixture_object_sha256']},indent=2))
    assert sha(positive['compiled_fixture_object'])==positive['compiled_fixture_object_sha256']
    for item in positive['dlls']:
        path=Path(item['path']);assert sha(path)==item['sha256'];shutil.copyfile(path,OUT/path.name)
    run(link,'native-link')
    run(['x86_64-w64-mingw32-objdump','-p',binary],'binary-imports')
    env={**os.environ,'WINEPREFIX':str(ROOT/'wineprefix'),'WINEARCH':'win64','WINEDEBUG':'-all'}
    native=run(['xvfb-run','-a','-s','-screen 0 1280x1024x24','python3',POS/'wine_owned.py',binary],'native-run',env=env,timeout=180,check=False)
    for name in units:
        profile=OUT/(name+'.gcda')
        if profile.exists():run(['x86_64-w64-mingw32-gcov','--json-format','-b','-c',profile],name+'-gcov',check=False)
    run(['git','diff','--exit-code',PIN,'--','src'],'source-after',cwd=REPO)
    assert original==source_path.read_bytes()
    assert all(sha(path)==record['sha256'] for path,record in inputs.items())
    output=(OUT/'native-run.log').read_text(errors='replace')
    cases=re.findall(r'^CASE_PASS ([a-z_]+) assertions=(\d+)\s*$',output,re.M)
    complete=re.findall(r'^COMPLETE cases=(\d+) assertions=(\d+) source_unmodified=1\s*$',output,re.M)
    expected=positive['expected_case_assertions']
    passed=native.returncode==0 and [[name,int(count)] for name,count in cases]==expected and complete==[('9','62')] and 'WX_ASSERT' not in output
    result={'status':'passed' if passed else 'failed','native_exit':native.returncode,'case_census':cases,'complete_records':complete,'native_run_count':1,'coverage_credit':False,'semantic_control_for':'Original debug1 format-type assertion only; changed production copy, never the original source','original_result_sha256':sha(POS/'RESULT.json'),'original_source_sha256':hashlib.sha256(original).hexdigest(),'variant_source_sha256':sha(source),'candidate_patch_sha256':sha(OUT/'candidate.patch'),'binary_sha256':sha(binary),'fixture_object_sha256':positive['compiled_fixture_object_sha256'],'same_wx_debug_level':1,'same_sdk':True,'actual_windows_os':False,'expected_case_assertions':expected,'steps':steps}
except BaseException as exc:
    result={'status':'failed','error_type':type(exc).__name__,'error':str(exc),'steps':steps,'coverage_credit':False}
after=snapshot();(OUT/'original-profiles-after.json').write_text(json.dumps(after,sort_keys=True,indent=2))
result['original_profiles_and_objects_unchanged']=before==after
if before!=after:result['status']='invalid';result['error']='Original profiles or objects changed'
(OUT/'RESULT.json').write_text(json.dumps(result,indent=2))
print(json.dumps({k:result.get(k) for k in ['status','native_exit','case_census','complete_records','error','original_profiles_and_objects_unchanged','coverage_credit']}))
