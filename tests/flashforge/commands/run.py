#!/usr/bin/env python3
from pathlib import Path
from build_support import SOURCE, run_profile
HERE=Path(__file__).resolve().parent
sources=[(HERE/'test_commands.cpp',True),(SOURCE/'ComCommand.cpp',True)]
sources += [(HERE/name,False) for name in ('collaborators.cpp','allocation_fault.cpp')]
sources += [(SOURCE/name,False) for name in ('MultiComUtils.cpp','MultiComEvent.cpp','WaitEvent.cpp','ComThreadPool.cpp')]
variants=[
 ('progress_threshold_inclusive','ComCommand.hpp','progress - inst->m_progress > 0.025','progress - inst->m_progress >= 0.025'),
 ('send_flag_from_wrong_field','ComCommand.hpp','m_sendGcodeData.levelingBeforePrint = m_comSendGcodeData.levelingBeforePrint;','m_sendGcodeData.levelingBeforePrint = m_comSendGcodeData.flowCalibration;'),
 ('video_result_limit_changed','ComCommand.hpp','data.clientId, data.accessToken, data.devId, 15, &m_wanTimeLapseVideoList.videoDatas,','data.clientId, data.accessToken, data.devId, 14, &m_wanTimeLapseVideoList.videoDatas,'),
 ('progress_advanced_before_event_delivery','ComCommand.hpp',
  '                inst->m_evtHandler->QueueEvent(new ComSendGcodeProgressEvent(\n                    COM_SEND_GCODE_PROGRESS_EVENT, inst->m_comId, inst->m_commandId, now, total));\n                inst->m_progress = progress;',
  '                inst->m_progress = progress;\n                inst->m_evtHandler->QueueEvent(new ComSendGcodeProgressEvent(\n                    COM_SEND_GCODE_PROGRESS_EVENT, inst->m_comId, inst->m_commandId, now, total));'),
]
if __name__=='__main__':
    raise SystemExit(run_profile('commands',HERE,sources,[SOURCE/'ComCommand.hpp'],variants,
        ['Original command bodies are compiled through the driver; network, manager and WAN boundaries are typed uninstrumented doubles.',
         'Original utility, event, wait and thread-pool support is linked unchanged and uninstrumented.',
         'Reconstructed tests do not inherit historical execution counts. Raw branches and missing source inventory remain visible.']))
