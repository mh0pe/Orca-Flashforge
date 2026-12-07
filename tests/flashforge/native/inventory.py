#!/usr/bin/env python3
"""List the exact utility bodies this lane targets, without implying global completeness."""
from pathlib import Path
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SOURCE=ROOT/'src/slic3r/GUI/FlashForge'


def bodies(path,pattern,scope=None):
    text=path.read_text();selected=text if scope is None else text[:text.index(scope)]
    entries=[]
    for match in re.finditer(pattern,selected,re.M):
        start=text.index('{',match.end());depth=1;end=start+1
        while depth:
            depth += (text[end]=='{')-(text[end]=='}');end+=1
        entries.append({'signature':text[match.start():start].strip(),'start_line':text.count('\n',0,match.start())+1,
                        'body_line':text.count('\n',0,start)+1,'end_line':text.count('\n',0,end)+1})
    return {'source':str(path.relative_to(ROOT)),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'explicit_bodies':entries}


def main():
    definitions=[]
    for name,classes in [('ComThreadPool.cpp','ComTaskThread|ComThreadPool'),('WaitEvent.cpp','WaitEvent'),('ComCommandQue.cpp','ComCommandQue')]:
        definitions.append(bodies(SOURCE/name,rf'^.*(?:{classes})::~?\w+\('))
    definitions.append(bodies(SOURCE/'FreeInDestructor.h',r'^    ~?FreeInDestructor(?:Arg)?\('))
    definitions.append(bodies(SOURCE/'Singleton.hpp',r'^    static T \*inst\('))
    definitions.append(bodies(SOURCE/'WanDevTokenMgr.hpp',r'^    (?:explicit )?(?:ScopedWanDevToken(?: &operator=)?|void unlockToken|const std::string &accessToken)\('))
    definitions.append(bodies(SOURCE/'ComCommand.hpp',r'^    (?:ComCommand|virtual ~ComCommand|int commandId|virtual bool isDup)\(',scope='class ComGetDevProduct'))
    events=SOURCE/'MultiComEvent.hpp';classes='|'.join(re.findall(r'^struct (\w+)',events.read_text(),re.M))
    definitions.append(bodies(events,rf'^    (?:{classes})(?: \*(?:Clone|MoveClone))?\('))
    payload={'schema_version':1,'complete_source_inventory':False,'scope':'Explicit utility bodies exercised by native tests. ComCommand.hpp is deliberately restricted to its base class; other command bodies belong to the commands suite.',
             'method':'Lexical inventory of simple named definitions, source-bound by SHA256. Compiler emission and execution records are separate evidence. This is not a C++ equivalence proof.',
             'definitions':definitions}
    (HERE/'source-obligations.json').write_text(json.dumps(payload,indent=2)+'\n')
    multicom=bodies(SOURCE/'MultiComUtils.cpp',r'^.*MultiComUtils::\w+\(')
    if len(multicom['explicit_bodies'])!=12:raise RuntimeError('Unexpected MultiComUtils definition inventory')
    (HERE.parent/'multicom/source-obligations.json').write_text(json.dumps({'schema_version':1,'complete_source_inventory':False,'scope':'All twelve original MultiComUtils.cpp definitions; hardware/proprietary protocol and other source remain separate obligations.',**multicom},indent=2)+'\n')
    print(json.dumps({'native_explicit_bodies':sum(len(file['explicit_bodies']) for file in definitions),'multicom_explicit_bodies':len(multicom['explicit_bodies'])}))


if __name__=='__main__':main()
