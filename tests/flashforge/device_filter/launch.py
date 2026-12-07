#!/usr/bin/env python3
"""Run the native popup profile on an owned Xvfb display with a real window manager."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job-work-root', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--launcher-dir', type=Path, required=True)
    parser.add_argument('--in-owned-display', action='store_true', help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not args.in_owned_display:
        return subprocess.run(['xvfb-run','-a','-s','-screen 0 1280x1024x24',sys.executable,
            str(Path(__file__).resolve()),*sys.argv[1:],'--in-owned-display']).returncode
    if not os.environ.get('DISPLAY'):
        raise RuntimeError('The owned X11 display is missing')
    folder=args.launcher_dir.resolve()
    if folder.exists() or not folder.is_relative_to(args.job_work_root.resolve()):
        raise RuntimeError('Use a fresh launcher directory inside the owned job root')
    folder.mkdir(parents=True)
    executable=Path(shutil.which('openbox') or '/missing-openbox').resolve()
    xprop=Path(shutil.which('xprop') or '/missing-xprop').resolve()
    argv=[str(executable),'--sm-disable']
    record={'schema_version':1,'coverage_credit':False,'window_manager_argv':argv,
        'window_manager_sha256':sha(executable),'xprop_sha256':sha(xprop),
        'launcher_sha256':sha(__file__),'display_geometry':'1280x1024x24',
        'window_manager_version':subprocess.check_output([str(executable),'--version'],text=True),
        'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
    native=None
    with (folder/'openbox.log').open('w') as log:
        wm=subprocess.Popen(argv,stdout=log,stderr=subprocess.STDOUT)
    try:
        deadline=time.monotonic()+10
        while True:
            if wm.poll() is not None:
                raise RuntimeError('The genuine window manager exited during setup')
            probe=subprocess.run([str(xprop),'-root','_NET_SUPPORTING_WM_CHECK'],capture_output=True,text=True)
            if probe.returncode==0 and 'window id # 0x' in probe.stdout:
                record['wm_property']=probe.stdout.strip()
                break
            if time.monotonic()>=deadline:
                raise RuntimeError('The window manager did not establish its native root property')
            time.sleep(.1)
        (folder/'environment.json').write_text(json.dumps(record,indent=2)+'\n')
        command=[sys.executable,str(Path(__file__).with_name('run.py')),
            '--job-work-root',str(args.job_work_root.resolve()),'--build-dir',str(args.build_dir.resolve())]
        record['native_command']=command
        with (folder/'native-runner.log').open('w') as log:
            native=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
            record['native_exit_code']=native.wait(timeout=3600)
        if wm.poll() is not None:
            raise RuntimeError('The window manager stopped before native verification finished')
        record['window_manager_identity_unchanged']=sha(executable)==record['window_manager_sha256']
        if not record['window_manager_identity_unchanged']:
            raise RuntimeError('The window manager changed during the run')
        return record['native_exit_code']
    finally:
        if native is not None and native.poll() is None:
            native.terminate()
            try: native.wait(timeout=10)
            except subprocess.TimeoutExpired: native.kill();native.wait()
        if wm.poll() is None:
            wm.terminate()
            try: wm.wait(timeout=10)
            except subprocess.TimeoutExpired: wm.kill();wm.wait()
        record['window_manager_exit_code']=wm.returncode
        record['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
        (folder/'receipt.json').write_text(json.dumps(record,indent=2)+'\n')

if __name__=='__main__':
    raise SystemExit(main())
