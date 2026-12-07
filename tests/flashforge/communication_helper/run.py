#!/usr/bin/env python3
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
COMMANDS=HERE.parent/'commands'
sys.path.insert(0,str(COMMANDS))
from build_support import SOURCE,run_profile
sources=[(SOURCE/'MultiComHelper.cpp',True),(HERE/'test_helper.cpp',False),(HERE/'collaborators.cpp',False),(COMMANDS/'allocation_fault.cpp',False)]
sources += [(SOURCE/name,False) for name in ('MultiComUtils.cpp','MultiComEvent.cpp','WaitEvent.cpp','ComThreadPool.cpp','WanDevTokenMgr.cpp')]
variants=[
 ('points_wrong_field','MultiComHelper.cpp','userAiPointsInfo.img2imgPoints = fnetUserAiPointsInfo->img2imgPoints;','userAiPointsInfo.img2imgPoints = fnetUserAiPointsInfo->txt2txtPoints;'),
 ('system_get_sends_token','MultiComHelper.cpp','nullptr, language.c_str(), target.c_str(), &responseData, msTimeout));','"unexpected-token", language.c_str(), target.c_str(), &responseData, msTimeout));'),
 ('request_counter_skips_id','MultiComHelper.cpp','int64_t requestId = m_requestNum++;\n    m_threadPool.post([=]() {\n        ScopedWanDevToken token = WanDevTokenMgr::inst()->getScopedToken();\n        char *message;',
  'int64_t requestId = ++m_requestNum;\n    m_threadPool.post([=]() {\n        ScopedWanDevToken token = WanDevTokenMgr::inst()->getScopedToken();\n        char *message;'),
 ('model_result_url_copied_from_type','MultiComHelper.cpp','jobState.models[i].modelUrl = fnetJobState->models[i].modelUrl;','jobState.models[i].modelUrl = fnetJobState->models[i].modelType;'),
]
if __name__=='__main__':
    raise SystemExit(run_profile('communication_helper',HERE,sources,[SOURCE/'MultiComHelper.cpp'],variants,
        ['Original MultiComHelper.cpp is instrumented with atomic counters. All original source files remain unchanged.',
         'Actual class objects, original thread-pool/token/utility code, real wx event delivery and genuine Boost.Log are used.',
         'Only typed network callbacks and the actual-class application-manager accessor/constructor are uninstrumented doubles.',
         'Requests are submitted serially or as an explicit three-request batch; arbitrary concurrent callers and token refresh are outside this scope.',
         'Response allocation failures exercise original RAII cleanup. Error fixtures supply defined ABI output values, not uninitialized memory.'],
        extra_flags=['-include','wx/event.h','-include','boost/log/trivial.hpp','-DBOOST_LOG_DYN_LINK'],
        extra_libs=['-lboost_log','-lboost_filesystem','-lboost_regex','-lboost_atomic','-lboost_date_time']))
