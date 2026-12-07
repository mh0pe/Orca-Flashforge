#!/usr/bin/env python3
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
COMMANDS=HERE.parent/'commands'
sys.path.insert(0,str(COMMANDS))
from build_support import SOURCE,run_profile
sources=[(SOURCE/'ComWanConn.cpp',True),(HERE/'test_wan_connection.cpp',False),(HERE/'collaborators.cpp',False),(COMMANDS/'allocation_fault.cpp',False)]
sources += [(SOURCE/name,False) for name in ('ComThreadPool.cpp','WaitEvent.cpp','WanDevTokenMgr.cpp','MultiComUtils.cpp','MultiComEvent.cpp')]
variants=[
 ('temperature_sent_as_light','ComWanConn.cpp','{ FNET_CONN_WRITE_TEMP_CTRL, &tempCtrl, topic, 1 }','{ FNET_CONN_WRITE_LIGHT_CTRL, &tempCtrl, topic, 1 }'),
 ('cloud_devices_all_use_first_identifier','ComWanConn.cpp','jobDatas[i].devIds = &jobData.devIds[i];','jobDatas[i].devIds = &jobData.devIds[0];'),
 ('login_wrong_qos','ComWanConn.cpp','writeData.topic = topic.c_str();\n        writeData.qos = 1;','writeData.topic = topic.c_str();\n        writeData.qos = 0;'),
 ('subscribe_only_two_attempts','ComWanConn.cpp','for (int i = 0; i < 3 && !m_threadExitEvent.get(); ++i) {\n            if (m_networkIntfc->connectionSubscribe','for (int i = 0; i < 2 && !m_threadExitEvent.get(); ++i) {\n            if (m_networkIntfc->connectionSubscribe'),
]
if __name__=='__main__':
    raise SystemExit(run_profile('wan_connection',HERE,sources,[SOURCE/'ComWanConn.cpp'],variants,
        ['Original ComWanConn, thread pool, wait, token, utility and event code run with typed network boundaries.',
         'Only ComWanConn.cpp is instrumented. Atomic GCC counters support actual concurrent callbacks.',
         'Actual wx queued events transfer payload ownership; worker shutdown is controlled through callback barriers.',
         'The null allocation success bug is characterized. Passing an invalid output pointer to reach the subsequent check is not attempted.',
         'Disconnected async execution is measured after a scheduling opportunity, not asserted as a scheduling-completeness proof.']))
