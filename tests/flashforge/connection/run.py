#!/usr/bin/env python3
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
COMMANDS=HERE.parent/'commands'
sys.path.insert(0,str(COMMANDS))
from build_support import SOURCE,run_profile
sources=[(HERE/'test_connection.cpp',True),(SOURCE/'ComConnection.cpp',True),(SOURCE/'ComCommandQue.cpp',True)]
sources += [(COMMANDS/name,False) for name in ('collaborators.cpp','allocation_fault.cpp')]
sources += [(SOURCE/name,False) for name in ('ComCommand.cpp','MultiComUtils.cpp','MultiComEvent.cpp','WaitEvent.cpp','ComThreadPool.cpp','WanDevTokenMgr.cpp')]
variants=[
 ('fifth_error_terminates_early','ComConnection.cpp','&& ++errorCnt > 5','&& ++errorCnt >= 5'),
 ('ready_event_wrong_connection','ComConnection.cpp','COM_CONNECTION_READY_EVENT, m_id, product, detail','COM_CONNECTION_READY_EVENT, m_id + 1, product, detail'),
 ('abort_does_not_cancel_callback','ComConnection.cpp','    sendGcode->abort();','    (void)sendGcode;'),
]
if __name__=='__main__':
    raise SystemExit(run_profile('connection',HERE,sources,[SOURCE/name for name in ('ComConnection.cpp','ComConnection.hpp','ComCommandQue.cpp')],variants,
        ['Real original worker, queue, scoped token and typed command implementations are used.',
         'The public QueueEvent boundary is captured synchronously and every owned payload is consumed.',
         'The LAN product allocation left unowned by failed detail initialization is measured, then explicitly reclaimed.',
         'No private access, fabricated class lifetime or production edit is used. Constructor allocation failures and real retry/poll waits execute.']))
