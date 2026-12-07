#!/usr/bin/env python3
"""Run the shared source-body inventory for the helper's measured file."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'commands'))
import inventory as base
base.PROFILES={'communication_helper':['MultiComHelper.cpp']}
if __name__=='__main__':
    base.main()
