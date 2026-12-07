#!/usr/bin/env python3
"""Restore exact source files from manifest.json without executing downloaded code."""
import argparse
import concurrent.futures
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from verify import safe_path

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    args=p.parse_args()
    root=args.root.resolve()
    manifest=json.loads((root/'manifest.json').read_text())
    def fetch(record):
        target=safe_path(root,record['path'])
        u=urllib.parse.urlparse(record['url'])
        if u.scheme!='https' or u.hostname!='raw.githubusercontent.com':
            raise ValueError('Unexpected download origin')
        data=None
        if target.exists():
            candidate=target.read_bytes()
            if hashlib.sha256(candidate).hexdigest()==record['sha256']:
                data=candidate
        if data is None:
            for attempt in range(3):
                try:
                    req=urllib.request.Request(record['url'],headers={'User-Agent':'Orca-Flashforge-reference-corpus/1'})
                    with urllib.request.urlopen(req,timeout=40) as response:
                        data=response.read(record['bytes']+1)
                    break
                except Exception:
                    if attempt==2:raise
                    time.sleep(1+attempt)
        blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if len(data)!=record['bytes'] or hashlib.sha256(data).hexdigest()!=record['sha256'] or blob!=record['git_blob_sha1']:
            raise ValueError('Downloaded identity mismatch: '+record['path'])
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        return record['path']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        files=list(pool.map(fetch,manifest['files']))
    print(json.dumps({'source_files_present_and_verified':len(files)}))

if __name__=='__main__':main()
