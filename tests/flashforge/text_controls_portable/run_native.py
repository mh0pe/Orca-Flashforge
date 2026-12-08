#!/usr/bin/env python3
"""Run the native GUI fixture; Linux owns a fresh Xvfb/Openbox display."""
from pathlib import Path
import subprocess
import sys


def main():
    binary = str(Path(sys.argv[1]).resolve())
    if sys.platform.startswith("linux") and "--inside-xvfb" not in sys.argv:
        return subprocess.call([
            "xvfb-run", "-a", "-s", "-screen 0 1280x1024x24 -nolisten tcp",
            sys.executable, str(Path(__file__).resolve()), binary, "--inside-xvfb",
        ])
    manager = None
    manager_log = None
    try:
        if "--inside-xvfb" in sys.argv:
            manager_log = open("openbox.log", "w")
            manager = subprocess.Popen(["openbox"], stdout=manager_log, stderr=subprocess.STDOUT)
        return subprocess.call([binary])
    finally:
        if manager is not None:
            manager.terminate()
            try:
                manager.wait(timeout=5)
            except subprocess.TimeoutExpired:
                manager.kill()
                manager.wait()
        if manager_log is not None:
            manager_log.close()


if __name__ == "__main__":
    sys.exit(main())
